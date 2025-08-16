from bcc import BPF
from dataproc import *
from model import *
import ctypes
import bcc
import os
import queue
import sys
import time
import logging
from datetime import datetime
from config import *
import threading
import pandas as pd
import traceback
import argparse

# stop signal for threads
stop_signal = threading.Event()
# lock for bpf(general)
bpf_general_lock = threading.Lock()
# lock for lsan_running_state specially
bpf_lsan_running_state_lock = threading.Lock()
# simulate mem_states after every alloc events
mem_state = []
# raw binary alloc event data's list
raw_alloc_events = {}           # pid -> queue of raw alloc events
# model for prediction
MODEL, SCALER = load_model()
# queue for final_features
final_features_queue = queue.Queue()
## lock for lsan_results
lsan_results_lock = threading.Lock()
## file lock
alloc_events_lock = threading.Lock()
## lock for raw_alloc_events
raw_alloc_events_lock = threading.Lock()

class LSANResult:
    def __init__(self, key, result):
        self.pid = result.pid  # 进程ID
        self.timestamp = key.value  # 时间戳
        self.raw_leak_bytes = result.leak_bytes  # 原始泄漏字节数
        self.lsan_check_epoch = result.lsan_check_epoch  # LSAN检查ID
        self.leak_bytes = None

        if self.pid not in lsan_results:
            lsan_results[self.pid] = {}

        # 当发送信号时必然已经是下一个epoch，所以该次检测的epoch是当前epoch - 1
        lsan_results[self.pid][self.lsan_check_epoch - 1] = self
        logging.info(self)

    def __repr__(self):
        return f"LSANResult: pid={self.pid}, lsan_check_epoch: {self.lsan_check_epoch}, timestamp: {self.timestamp}, raw_leak_bytes: {self.raw_leak_bytes}"

def setup_logging():
    """
    设置日志记录
    
    Args:
        log_dir: 日志文件目录
    """
    # 确保日志目录存在
    log_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'log')
    os.makedirs(log_dir, exist_ok=True)
    
    # 使用固定的日志文件名
    log_filename = os.path.join(log_dir, 'sampler.log')
    
    # 配置日志记录器
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler(log_filename, encoding='utf-8', mode='w'),  # 使用覆盖模式
        ],
        force=True  # 强制重新配置
    )
    
    return log_filename

# --- 快速接收线程的目标函数 ---
def perf_buffer_poll_thread(bpf):
    """
    [数据搬运工]
    这个线程的唯一职责：从Perf Buffer读取事件，放入全局队列。
    """
    def perf_event_callback(cpu, data, size):
        """这是由 bcc 调用的回调函数，它必须极快地返回。"""
        # 直接将原始事件数据放入队列，不做任何处理
        raw_alloc_event = bpf["alloc_events"].event(data)   # parse immediately
        with raw_alloc_events_lock:
            if raw_alloc_event.pid not in raw_alloc_events.keys():
                raw_alloc_events[raw_alloc_event.pid] = queue.Queue()  # 初始化一个新的队列
            raw_alloc_events[raw_alloc_event.pid].put(raw_alloc_event)  # 将原始事件数据放入对应的队列中

    with bpf_general_lock:
        # 打开 Perf Buffer 并将回调函数关联起来
        bpf["alloc_events"].open_perf_buffer(perf_event_callback, page_cnt=8192)
    
    # 循环轮询 Perf Buffer，直到收到停止信号
    # bcc 会在后台处理事件并调用我们的回调函数
    while not stop_signal.is_set():
        try:
            with bpf_general_lock:
                bpf.perf_buffer_poll(timeout=100)
        except Exception:
            logging.exception("Error in perf_buffer_poll_thread: ")
            break

    return

def sending_signal(pid):
    """发送LSAN检查信号到指定进程"""
    try:
        os.kill(pid, LSAN_CHECK_SIGNAL)

    except Exception as e:
        logging.warning(f"Warning in sending_signal: {e}")
        return

    return

def polling_lsan_output_map(bpf):
    """轮询LSAN输出BPF map，解析泄漏信息"""
    try:
        while not stop_signal.is_set():
            # 获取lsan_output map
            try:
                with bpf_general_lock:
                    lsan_map = bpf["lsan_output"]
                    
                    # 遍历BPF map中的所有条目
                    for key, result in lsan_map.items():
                        try:
                            # 检查是否已处理
                            if result.processed == 0:  # 未处理
                                LSANResult(key, result)
                                
                                # 标记为已处理
                                result.processed = 1
                                lsan_map[key] = result
                                
                        except Exception as e:
                            logging.exception(f"Error processing LSAN map entry: {e}")
                            continue

            except Exception as e:
                logging.exception(f"Error accessing lsan_output map: {e}")
            
            time.sleep(0)  # 避免过于频繁的轮询
            
    except Exception as e:
        logging.exception(f"Error in LSAN polling: {e}")
        stop_signal.set()

    return

def setup_lsan_environment():
    """
    设置LeakSanitizer环境变量
    """
    lsan_options = [
        'print_stats=1',          # 打印统计信息
        'report_objects=1',       # 报告泄漏对象
        'print_suppressions=0',   # 不打印抑制信息
        'check_printf=1',         # 检查printf相关泄漏
        'use_stacks=1',           # 使用栈信息
        'malloc_context_size=30'  # 栈深度
    ]
    
    os.environ['LSAN_OPTIONS'] = ':'.join(lsan_options)
    os.environ['ASAN_OPTIONS'] = 'detect_leaks=1:abort_on_error=0'
    
    logging.info("LSAN environment configured:")
    logging.info(f"LSAN_OPTIONS: {os.environ['LSAN_OPTIONS']}")
    logging.info(f"ASAN_OPTIONS: {os.environ['ASAN_OPTIONS']}")

def check_process_lsan_status(pid):
    """
    检查进程是否启用了LSAN，并尝试获取泄漏信息
    """
    try:
        # 检查进程的环境变量
        with open(f"/proc/{pid}/environ", "rb") as f:
            environ_data = f.read().decode('utf-8', errors='ignore')
            env_vars = environ_data.split('\x00')
            
            has_lsan = False
            for var in env_vars:
                if 'LSAN_OPTIONS' in var or 'ASAN_OPTIONS' in var:
                    if 'detect_leaks=1' in var or 'LSAN_OPTIONS' in var:
                        has_lsan = True
                        break
            
            return has_lsan
    except Exception:
        return False

# auto finding libc path
def find_libc_path(pid=None):
    """自动检测 libc 路径"""
    if pid is None:
        # 尝试常见默认路径
        default_paths = [
            "/lib/x86_64-linux-gnu/libc.so.6",
            "/lib64/libc.so.6",
            "/lib/libc.so.6",
            "/usr/lib/libc.so"
        ]
        for path in default_paths:
            if os.path.exists(path):
                return path
        return None
    
    # 从目标进程的 maps 文件中查找 libc
    try:
        with open(f"/proc/{pid}/maps", "r") as f:
            for line in f:
                if "libc-" in line and ".so" in line and "r-xp" in line:
                    parts = line.split()
                    if len(parts) > 5:
                        return parts[5]
    except Exception:
        pass
    return None

def find_liblsan_path(pid=None):
    """自动检测 LSAN 库路径"""
    if pid is None:
        # 尝试常见默认路径
        default_paths = [
            "/lib/x86_64-linux-gnu/liblsan.so.0",
            "/lib64/liblsan.so.0",
            "/lib/liblsan.so.0",
            "/usr/lib/x86_64-linux-gnu/liblsan.so.0",
            "/usr/lib64/liblsan.so.0",
            "/usr/lib/liblsan.so.0"
        ]
        for path in default_paths:
            if os.path.exists(path):
                return path
        return None
    
    # 从目标进程的 maps 文件中查找 LSAN 相关库
    try:
        with open(f"/proc/{pid}/maps", "r") as f:
            for line in f:
                if ("libasan" in line or "liblsan" in line) and ".so" in line and "r-xp" in line:
                    parts = line.split()
                    if len(parts) > 5:
                        return parts[5]
    except Exception:
        pass
    return None

# polling the fifo to manage target processes:
def polling_target(bpf):
    """Poll target_processes BPF map and mirror into userspace 'processes'.

    Avoid deadlock by NOT nesting bpf_general_lock and processes_lock in opposite order
    elsewhere. We read a snapshot of the BPF map under bpf_general_lock, then release it
    before acquiring processes_lock to modify shared state.
    """
    try:
        new_added_list = []
        while not stop_signal.is_set():
            # Take snapshot of BPF map
            try:
                with bpf_general_lock:
                    target_processes = bpf.get_table("target_processes")
                    snapshot = list(target_processes.items())
            except Exception as e:
                logging.exception(f"Error reading target_processes map: {e}")
                time.sleep(0.05)
                continue

            # Process snapshot without holding bpf_general_lock
            for pid_key, process_i in snapshot:
                pid_val = pid_key.value
                added = False
                with processes_lock:
                    if pid_val not in processes:
                        processes[pid_val] = {
                            'start_timestamp': process_i.start_timestamp,
                            'comm': process_i.comm.decode('utf-8', errors='ignore'),
                            'current_epoch': 0,
                            'ended': False,
                        }
                        new_added_list.append(pid_val)
                        added = True
                    if process_i.is_end == 1 and pid_val in processes:
                        processes[pid_val]['ended'] = True
                if added:
                    logging.info(f"New target process added: PID = {pid_val}")
                    print(f"New target process added: PID = {pid_val}")

            time.sleep(0.01)
    except Exception as e:
        logging.exception(f"Error in polling target processes: {e}")
        stop_signal.set()
    logging.info(f"total target processes: {len(new_added_list)}")
    return


def mount_bpf_filesystem():
    """确保 BPF 文件系统已挂载"""
    mount_point = "/sys/fs/bpf"
    if not os.path.exists(mount_point):
        os.makedirs(mount_point, exist_ok=True)
    
    # 检查是否已挂载
    if not os.path.ismount(mount_point):
        os.system(f"sudo mount -t bpf bpf {mount_point}")

def create_and_pin_map(bpf):
    """创建并固定 target_processes map"""
    map_path = "/sys/fs/bpf/target_processes"
    
    # 如果 map 已存在，直接返回
    if os.path.exists(map_path):
        logging.info(f"Map already exists at {map_path}")
        return
    
    # 获取 map 的文件描述符
    try:
        # 从 BCC 获取 map 对象
        target_map = bpf["target_processes"]
        map_fd = target_map.map_fd
        
        # 固定 map 到文件系统
        ret = bcc.lib.bpf_obj_pin(map_fd, map_path.encode())
        if ret != 0:
            raise RuntimeError(f"Failed to pin map: {ctypes.get_errno()}")
        
        logging.info(f"Successfully pinned map at {map_path}")
        
        # 设置权限
        os.chmod(map_path, 0o666)
        
    except Exception as e:
        logging.exception(f"Failed to pin map: {e}")
        # 回退到使用 bpftool
        os.system("sudo bpftool map create /sys/fs/bpf/target_processes " +
                  "type hash key 8 value 4 entries 64 name target_processes")
        os.system("sudo chmod 666 /sys/fs/bpf/target_processes")

def create_and_pin_lsan_map(bpf):
    """创建并固定 lsan_output map"""
    map_path = "/sys/fs/bpf/lsan_output"
    
    # 如果 map 已存在，直接返回
    if os.path.exists(map_path):
        logging.info(f"LSAN Map already exists at {map_path}")
        return
    
    # 获取 map 的文件描述符
    try:
        # 从 BCC 获取 map 对象
        lsan_map = bpf["lsan_output"]
        map_fd = lsan_map.map_fd
        
        # 固定 map 到文件系统
        ret = bcc.lib.bpf_obj_pin(map_fd, map_path.encode())
        if ret != 0:
            raise RuntimeError(f"Failed to pin LSAN map: {ctypes.get_errno()}")
        
        logging.info(f"Successfully pinned LSAN map at {map_path}")
        
        # 设置权限
        os.chmod(map_path, 0o666)
        
    except Exception as e:
        logging.exception(f"Failed to pin LSAN map: {e}")
        # 回退到使用 bpftool
        os.system("sudo bpftool map create /sys/fs/bpf/lsan_output " +
                  "type hash key 8 value 24 entries 1024 name lsan_output")
        os.system("sudo chmod 666 /sys/fs/bpf/lsan_output")

def create_and_pin_lsan_running_state_map(bpf):
    """创建并固定 lsan_running_state map"""
    map_path = "/sys/fs/bpf/lsan_running_state"
    
    # 如果 map 已存在，直接返回
    if os.path.exists(map_path):
        logging.info(f"LSAN running state Map already exists at {map_path}")
        return
    
    # 获取 map 的文件描述符
    try:
        # 从 BCC 获取 map 对象
        lsan_running_state_map = bpf["lsan_running_state"]
        map_fd = lsan_running_state_map.map_fd
        
        # 固定 map 到文件系统
        ret = bcc.lib.bpf_obj_pin(map_fd, map_path.encode())
        if ret != 0:
            raise RuntimeError(f"Failed to pin lsan_running_state map: {ctypes.get_errno()}")
        
        logging.info(f"Successfully pinned lsan_running_state map at {map_path}")
        
        # 设置权限
        os.chmod(map_path, 0o666)
        
    except Exception as e:
        logging.exception(f"Failed to pin lsan_running_state map: {e}")
        # 回退到使用 bpftool
        os.system("sudo bpftool map create /sys/fs/bpf/lsan_running_state " +
                  "type hash key 8 value 4 entries 1024 name lsan_running_state")
        os.system("sudo chmod 666 /sys/fs/bpf/lsan_running_state")

class MemBlock:
    def __init__(self, pid, size, timestamp, addr):
        self.pid = pid                      # Process ID
        self.size = size                    # Size of the allocation
        self.timestamp = timestamp          # Timestamp of the event
        self.addr = addr                    # Address of the allocated memory

    def __repr__(self):
        return f"pid: {self.pid}, size: {self.size}, timestamp: {self.timestamp}, addr: {self.addr}\n"

# trace the allocation events
def trace_alloc_events(bpf, args):
    try:
        print("Start tracing and analyzing allocation events...\n")
        logging.info("Start tracing and analyzing allocation events...\n")

        while not stop_signal.is_set():
            # 处理原始分配事件数据
            for pid, process_raw_alloc_events in raw_alloc_events.items():
                with processes_lock:
                    if pid not in processes.keys():
                        continue

                # clear the alloc_events
                alloc_events[pid] = []
                # clear the junior features
                junior_features[pid] = {}

                while not process_raw_alloc_events.empty():
                    try:
                        raw_alloc_event = process_raw_alloc_events.get(timeout=0.1)  # 阻塞获取，超时0.1秒
                    except queue.Empty:
                        continue

                    alloc_event = AllocEvent(
                        pid=raw_alloc_event.pid,
                        timestamp=raw_alloc_event.timestamp,
                        addr=raw_alloc_event.addr,
                        size=raw_alloc_event.size,
                        alloc_type=raw_alloc_event.alloc_type,
                        # alloc_site=raw_alloc_event.alloc_site,
                        prev_ptr=raw_alloc_event.prev_ptr,
                        prev_timestamp=raw_alloc_event.prev_timestamp  # paired alloc's timestamp
                    )
                    alloc_events[pid].append(alloc_event)

                if len(alloc_events[pid]) == 0:
                    time.sleep(0.08)  # 取样周期：80ms
                    continue

                logging.info(f"Found {len(alloc_events[pid])} alloc events for PID: {pid}, start extracting features...")
                # extract junior features
                logging.info(f"AllocEvent构造完成，开始提取特征，PID: {pid}, AllocEvent数量: {len(alloc_events[pid])}")
                extract_junior_features_run_time(alloc_events[pid])
                # extract instantaneous and window features
                logging.info(f"提取初级特征完成，PID: {pid}, Epoch数量：{len(junior_features[pid].keys())}，开始提取最终特征...")
                current_final_features = extract_features_run_time(pid)    # 设置is_runtime=True，表示这是运行时提取，不需要提取leak bytes
                # logging.info(current_final_features)
                # put final features into queue
                logging.info(f"提取最终特征完成，PID: {pid}, Epoch数量：{len(junior_features[pid].keys())}，插入到最终特征Queue中...")
                final_features_queue.put((pid, current_final_features))
                if args.sync_send_signal:
                    # 如果是同步发送信号，则直接发送信号
                    sending_signal(pid)

            time.sleep(0.08) # 取样周期：约80ms
            
        # store the allocation events and the analysis results in a file
        logging.info(f"Stop Tracing and Data collected and saved to {log_filename}\n")

    except Exception as e:
        logging.exception(f"Error in trace_alloc_events: {e}")
        stop_signal.set()
        return

    return

check_info = {} # pid -> check_info: {'check_times': int, 'leak_times': int}
def model_analyzing(args):
    """模型分析入口函数"""
    while not stop_signal.is_set():
        try:
            # 等待直到队列中有数据
            pid, current_final_features = final_features_queue.get(timeout=1)
            logging.info(f"从队列中获取到PID: {pid}的最终特征，开始执行模型分析...")

            with processes_lock:
                if pid not in processes.keys():
                    logging.warning(f"PID {pid} has no final features, skipping...")
                    continue

            current_feature_vector = [current_final_features.get(feature_name, 0) for feature_name in ALL_FEATURE_NAMES]
            df = pd.DataFrame([current_feature_vector], columns=ALL_FEATURE_NAMES)

            # 标准化处理
            scaled_features = SCALER.transform(df)
            # 进行模型分析
            result = MODEL.predict(scaled_features)

            # update check_info
            if pid not in check_info.keys():
                check_info[pid] = {'check_times': 0, 'leak_times': 0}
            check_info[pid]['check_times'] += 1

            if bool(result[0]):
                check_info[pid]['leak_times'] += 1
                logging.info(f"检测到内存泄漏，向进程 {pid} 发送信号...")
                # if not args.sync_send_signal:
                #     sending_signal(pid)

            logging.info(f"Model prediction for PID {pid}: {bool(result[0])}")

        except queue.Empty:
            time.sleep(0)
            continue
        except Exception as e:
            logging.exception(f"Error in model_analyzing: {e}")
            stop_signal.set()
            return

        time.sleep(0)

    return

if __name__ == "__main__":
    # 设置日志记录
    log_filename = setup_logging()
    logging.info(f"setup logging to {log_filename}")

    # 设置LSAN环境变量
    setup_lsan_environment()
    
    # ensure BPF filesystem is mounted and create/pin the map
    mount_bpf_filesystem()

    bpf = BPF(src_file="sampler.bpf.c")

    create_and_pin_map(bpf)
    create_and_pin_lsan_map(bpf)
    create_and_pin_lsan_running_state_map(bpf)

    # 首先尝试查找LSAN库，如果找不到再使用libc
    lsan_path = find_liblsan_path()
    libc_path = find_libc_path()
    
    # 确定使用哪个库和符号
    if lsan_path:
        target_lib = lsan_path
        malloc_sym = "malloc"
        calloc_sym = "calloc"
        realloc_sym = "realloc"
        free_sym = "free"
        logging.info(f"Using LSAN intercepted functions from: {lsan_path}")
    elif libc_path:
        target_lib = libc_path
        malloc_sym = "malloc"
        calloc_sym = "calloc"
        realloc_sym = "realloc"
        free_sym = "free"
        logging.info(f"Using standard libc functions from: {libc_path}")
    else:
        logging.info("Failed to find either LSAN or libc library. Exiting.")
        sys.exit(1)
    
    # attach probes for alloc and free function
    try:
        # attach malloc uprobe
        bpf.attach_uprobe(name=target_lib, sym=malloc_sym, fn_name="malloc_entry")
        # attach malloc uretprobe
        bpf.attach_uretprobe(name=target_lib, sym=malloc_sym, fn_name="malloc_ret")

        # attach calloc uprobe
        bpf.attach_uprobe(name=target_lib, sym=calloc_sym, fn_name="calloc_entry")
        # attach calloc uretprobe
        bpf.attach_uretprobe(name=target_lib, sym=calloc_sym, fn_name="calloc_ret")

        # attach realloc uprobe
        bpf.attach_uprobe(name=target_lib, sym=realloc_sym, fn_name="realloc_entry")
        # attach realloc uretprobe
        bpf.attach_uretprobe(name=target_lib, sym=realloc_sym, fn_name="realloc_ret")

        # attach free uprobe
        bpf.attach_uprobe(name=target_lib, sym=free_sym, fn_name="free_enter")
        
        # attach munmap system call probe for memory unmapping tracking
        bpf.attach_kprobe(event="__x64_sys_munmap", fn_name="munmap_exit")
        
        # attach exit system call probe for process cleanup
        bpf.attach_kprobe(event="__x64_sys_exit", fn_name="exit_exit")
        bpf.attach_kprobe(event="__x64_sys_exit_group", fn_name="exit_exit")
        
        logging.info(f"Successfully attached probes to {target_lib} and system calls")
    except Exception as e:
        logging.exception(f"Failed to attach probes to {target_lib} or system calls: {e}")
        traceback.print_exc()
        sys.exit(1)

    parser = argparse.ArgumentParser(description="Sampler for memory leak detection using BPF and LSAN")
    parser.add_argument("--sync-send-signal", action="store_true",
                        help="Synchronously send LSAN check signal to target processes in every loop of trace_alloc_events")
    args = parser.parse_args()

    # create threads for polling and tracing
    t1 = threading.Thread(target=polling_target, args=(bpf,))
    t2 = threading.Thread(target=trace_alloc_events, args=(bpf, args))
    t3 = threading.Thread(target=polling_lsan_output_map, args=(bpf,))
    t4 = threading.Thread(target=perf_buffer_poll_thread, args=(bpf,))
    t5 = threading.Thread(target=model_analyzing, args=(args,))

    # start the threads
    t1.start()
    t2.start()
    t3.start()
    t4.start()
    t5.start()

    def handle_sigint(signum, frame):
        stop_signal.set()
        logging.info("Received SIGINT (Ctrl+C), Stop tracing...")
        print("Received SIGINT (Ctrl+C), Stop tracing...")

    signal.signal(signal.SIGINT, handle_sigint)
    while not stop_signal.is_set():
        time.sleep(1)

    # wait for the threads to finish
    print("Waiting for t1 (polling_target)...")
    logging.info("Waiting for t1 (polling_target)...")
    t1.join()
    print("t1 finished")
    logging.info("t1 finished")

    print("Waiting for t2 (trace_alloc_events)...")
    logging.info("Waiting for t2 (trace_alloc_events)...")
    t2.join() 
    print("t2 finished")
    logging.info("t2 finished")

    print("Waiting for t3 (polling_lsan_output_map)...")
    logging.info("Waiting for t3 (polling_lsan_output_map)...")
    t3.join()
    print("t3 finished")
    logging.info("t3 finished")

    print("Waiting for t4 (perf_buffer_poll_thread)...")
    logging.info("Waiting for t4 (perf_buffer_poll_thread)...")
    t4.join()
    print("t4 finished")
    logging.info("t4 finished")

    print("Waiting for t5 (model_analyzing)...")
    logging.info("Waiting for t5 (model_analyzing)...")
    t5.join()
    print("t5 finished")
    logging.info("t5 finished")
    logging.info("check_info summary:")
    for pid, info in check_info.items():
        logging.info(f"PID {pid} - Check Times: {info['check_times']}, Leak Times: {info['leak_times']}")
    
    logging.info("All threads finished.")

    # 启动模型训练
    if final_features:
        logging.info("="*60)
        logging.info("开始模型训练...")
        logging.info(f"收集到 {len(final_features)} 个进程的时序特征数据:")
        for pid, epochs in final_features.items():
            logging.info(f"  PID {pid}: 总共 {len(epochs.keys())} 个时序样本")
            
        # 训练基于LSAN标签的模型
        logging.info("开始训练基于LSAN标签的监督学习模型...详细日志请见model/model_training.log")
        print("开始训练基于LSAN标签的监督学习模型...详细日志请见model/model_training.log")
        try:
            # 训练回归模型（预测泄漏字节数）
            ## 训练随机森林模型
            logging.info("开始训练分类模型，Model Type: LightGBM，Training Type: Classification")
            random_forest_model = train_model(
                final_features,
                test_size=0.2, 
                model_type='LightGBM',
                training_type='Classification'
            )
            
            if random_forest_model:
                logging.info("✓ 分类模型训练成功")
                logging.info(f"  特征数量: {random_forest_model['training_info']['n_features']}")
                logging.info(f"  准确率: {random_forest_model['training_info']['accuracy']:.2f}")
            
            logging.info("监督学习模型训练完成")
            print("监督学习模型训练完成")
            
        except Exception as e:
            print(f"监督学习模型训练失败，详情见log/sampler_for_training.log")
            logging.exception(f"监督学习模型训练失败: {e}")
        
        logging.info("="*60)
        logging.info("所有模型训练完成.")
    else:
        logging.info("No temporal features found, start training failed.")

    if os.path.exists("/sys/fs/bpf/target_processes"):
        os.remove("/sys/fs/bpf/target_processes")
        logging.info("Removed pinned map /sys/fs/bpf/target_processes")
    if os.path.exists("/sys/fs/bpf/lsan_output"):
        os.remove("/sys/fs/bpf/lsan_output")
        logging.info("Removed pinned map /sys/fs/bpf/lsan_output")
    if os.path.exists("/sys/fs/bpf/lsan_running_state"):
        os.remove("/sys/fs/bpf/lsan_running_state")
        logging.info("Removed pinned map /sys/fs/bpf/lsan_running_state")

    print("Tracing terminated.")
    logging.info("Tracing terminated.")