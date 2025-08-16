from bcc import BPF
from dataproc import *
from model import *
import ctypes
import argparse
import bcc
import os
import sys
import time
import config
import logging
from datetime import datetime
from config import *
import threading
import traceback

# stop signal for threads
stop_signal = threading.Event()
# lock for bpf(general)
bpf_general_lock = threading.Lock()
# lock for lsan_running_state specially
bpf_lsan_running_state_lock = threading.Lock()
# raw binary alloc event data's list
raw_alloc_events = []
## lock for lsan_results
lsan_results_lock = threading.Lock()
## file lock
alloc_events_lock = threading.Lock()
# non_new process start time
non_new_events_time = None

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
    log_filename = os.path.join(log_dir, 'sampler_for_training.log')
    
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
        global non_new_events_time
        non_new_events_time = time.time()  # 重置非新进程开始时间
        raw_alloc_event = bpf["alloc_events"].event(data)   # parse immediately
        raw_alloc_events.append(raw_alloc_event)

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

def sending_signal():
    """Periodically send LSAN signal to target processes when a new epoch begins.

    Deadlock avoidance: NEVER hold processes_lock while holding bpf_general_lock. We snapshot
    process state first (under processes_lock), then operate on BPF maps (under bpf_general_lock),
    and finally update per-process epoch back under processes_lock.
    """
    try:
        while not stop_signal.is_set():
            current_time = time.monotonic_ns()

            # Snapshot processes to avoid holding processes_lock while working with BPF maps
            with processes_lock:
                proc_snapshot = [
                    (pid, info['start_timestamp'], info['current_epoch'], info['ended'])
                    for pid, info in processes.items()
                ]

            for pid, start_ts, recorded_epoch, ended in proc_snapshot:
                if ended:
                    continue
                try:
                    current_epoch = calculate_epoch(start_ts, current_time)
                except Exception as e:
                    logging.error(f"calculate_epoch failed for PID {pid}: {e}")
                    continue

                if current_epoch <= recorded_epoch:
                    continue  # nothing new

                # Interact with BPF map separately
                try:
                    with bpf_lsan_running_state_lock:
                        lsan_running_state_table = bpf.get_table("lsan_running_state")
                        # Key format: upper 32 bits TGID, lower 32 bits PID (main thread => pid)
                        pid_tgid_val = (pid << 32) | pid
                        key = ctypes.c_uint64(pid_tgid_val)
                        try:
                            state = lsan_running_state_table[key]
                        except KeyError:
                            # Entry not yet present; skip until created
                            continue
                        if state.value != 0:
                            continue  # already running

                        try:
                            os.kill(pid, LSAN_CHECK_SIGNAL)
                            # Mark LSAN running state = 1
                            lsan_running_state_table[key] = ctypes.c_uint32(1)
                        except OSError as e:
                            logging.error(f"Failed to send LSAN check signal to PID {pid}: {e}")
                            continue

                except Exception as e:
                    logging.exception(f"Error operating on lsan_running_state for PID {pid}: {e}")
                    continue

                # Update epoch after successful signal
                with processes_lock:
                    if pid in processes and processes[pid]['current_epoch'] < current_epoch:
                        processes[pid]['current_epoch'] = current_epoch
                        logging.info(f"Sent LSAN check signal to PID {pid} at epoch {current_epoch}")
                        print(f"Sent LSAN check signal to PID {pid} at epoch {current_epoch}")

            time.sleep(0.015)  # slight backoff reduces contention

    except Exception as e:
        logging.exception(f"Error in sending_signal: {e}")
        stop_signal.set()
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

    results_list = [results for results in lsan_results.values()]
    sum_results_num = sum(len(results) for results in results_list)
    logging.info(f"LSAN polling thread terminated, found {sum_results_num} LSAN results")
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
def polling_target(bpf, args):
    """Poll target_processes BPF map and mirror into userspace 'processes'.

    Avoid deadlock by NOT nesting bpf_general_lock and processes_lock in opposite order
    elsewhere. We read a snapshot of the BPF map under bpf_general_lock, then release it
    before acquiring processes_lock to modify shared state.
    """
    try:
        new_added_list = []
        global non_new_events_time
        non_new_events_time = time.time()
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
                        # fresh the non-new process start time
                        non_new_events_time = time.time()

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

            # auto stop tracing for training models in batch
            if args.auto_stop_trace and time.time() - non_new_events_time > 5:
                # 如果超过6秒没有新进程添加，自动结束tracing
                logging.info("No new target processes for 5 seconds, trying to stop tracing...")
                print("No new target processes for 5 seconds, trying to stopping tracing...")
                stop_signal.set()
                return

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

RAW_DATA_THREAD_NUM = 16  # 16线程处理（默认）

# 专门用于处理样本的线程，通过多线程来分散脚本压力
# @param thread: 本次处理的第n号线程
# @param bpf: BPF对象
# @param f: 日志文件对象
def processing_raw_data(thread, bpf):
    try:
        # 根据线程号计算该线程处理的事件范围
        data_num = len(raw_alloc_events) / RAW_DATA_THREAD_NUM
        if thread == RAW_DATA_THREAD_NUM - 1:
            raw_alloc_events_to_process = raw_alloc_events[int(thread * data_num):] # 如果是最后一个线程，处理剩下所有数据
        else:
            raw_alloc_events_to_process = raw_alloc_events[int(thread * data_num):int((thread + 1) * data_num)]

        # 处理分配事件，并将分配事件与泄漏结果关联
        for alloc_data in raw_alloc_events_to_process:
            # 检查是否是有效数据
            try:
                # 验证必需的属性是否存在
                required_attrs = ['pid', 'timestamp', 'addr', 'size', 'alloc_type', 'alloc_site', 'prev_ptr']
                missing_attrs = []
                
                for attr in required_attrs:
                    if not hasattr(alloc_data, attr):
                        missing_attrs.append(attr)
                
                if missing_attrs:
                    logging.warning(f"Skipping corrupted event - missing attributes: {missing_attrs}")
                    continue
                
                # 验证基本数据类型和范围
                if not isinstance(alloc_data.pid, (int, type(ctypes.c_uint32().value))):
                    logging.warning(f"Skipping event - invalid pid type: {type(alloc_data.pid)}")
                    continue
                    
                if alloc_data.pid not in processes.keys():
                    logging.warning(f"Skipping event - pid is {alloc_data.pid}, likely corrupted")
                    continue
                
                if not isinstance(alloc_data.alloc_type, (int, type(ctypes.c_uint32().value))) or alloc_data.alloc_type > 4:
                    logging.warning(f"Skipping event - invalid alloc_type: {alloc_data.alloc_type}")
                    continue
                
                if alloc_data.size < 0 or alloc_data.size > (1 << 40):  # 1TB limit as sanity check
                    logging.warning(f"Skipping event - invalid size: {alloc_data.size}")
                    continue

            except Exception as e:
                logging.warning(f"Skipping corrupted event - validation error: {e}")
                continue

            # 创建 AllocEvent 对象
            try:
                alloc_event = AllocEvent(
                    pid=alloc_data.pid,
                    timestamp=alloc_data.timestamp,
                    addr=alloc_data.addr,
                    size=alloc_data.size,
                    alloc_type=alloc_data.alloc_type,
                    # alloc_site=alloc_data.alloc_site,
                    prev_ptr=alloc_data.prev_ptr,
                    prev_timestamp=alloc_data.prev_timestamp  # paired alloc's timestamp
                )
            
                # insert into global alloc_events dict
                with alloc_events_list_lock:
                    if alloc_event.pid not in alloc_events.keys():
                        alloc_events[alloc_event.pid] = []
                    alloc_events[alloc_event.pid].append(alloc_event)

            except Exception as e:
                logging.warning(f"Failed to create AllocEvent: {e}")
                continue

    except Exception as e:
        logging.exception(f"Error in processing_raw_data: {e}")
        stop_signal.set()

    return

def sort_alloc_events_and_calculate_leak_bytes():
    try:
        # sort the alloc_events by timestamp
        for process_alloc_events in alloc_events.values():
            process_alloc_events.sort(key=lambda x: x.timestamp)

        # calculate leak bytes for each lsan_result
        for lsan_check_epochs in lsan_results.values():
            sorted_epochs = sorted(lsan_check_epochs.keys())
            if not sorted_epochs:
                continue

            for epoch in sorted_epochs:
                lsan_result = lsan_check_epochs[epoch]
                prev_result = lsan_check_epochs.get(epoch - 1, None)
                
                if prev_result:
                    # 计算泄漏字节数
                    lsan_result.leak_bytes = lsan_result.raw_leak_bytes - prev_result.raw_leak_bytes
                else:
                    lsan_result.leak_bytes = lsan_result.raw_leak_bytes  # 第一个epoch的泄漏字节数就是原始值    

                logging.info(f"lsan result calculated: {lsan_result.pid}, epoch: {epoch}, leak_bytes: {lsan_result.leak_bytes}")

    except Exception as e:
        logging.exception(f"Error in sort_alloc_events_and_calculate_leak_bytes: {e}")
        stop_signal.set()

    return

ALLOC_EVENTS_THREAD_NUM = 32  # 32线程处理（默认）

def preprocessing_alloc_events(thread, bpf, f):
    # 提取特征
    for pid, process_alloc_events in alloc_events.items():
        # 根据线程号计算该线程处理的事件范围
        data_num = len(process_alloc_events) / ALLOC_EVENTS_THREAD_NUM
        if thread == ALLOC_EVENTS_THREAD_NUM - 1:
            events_to_process = process_alloc_events[int(thread * data_num):] # 如果是最后一个线程，处理剩下所有数据
        else:
            events_to_process = process_alloc_events[int(thread * data_num):int((thread + 1) * data_num)]

        try:
            for alloc_event in events_to_process:
                with alloc_events_lock:
                    f.write("\n=============================alloc events=============================\n")
                    if alloc_event.alloc_type == 2:  # realloc
                        f.write(f"PID: {pid}, Timestamp: {alloc_event.timestamp}, Type: {alloc_types[alloc_event.alloc_type]}, Size: {alloc_event.size}, Address: {alloc_event.addr}, Previous Pointer: {alloc_event.prev_ptr}, Previous timestamp: {alloc_event.prev_timestamp}\n")
                    else:
                        f.write(f"PID: {pid}, Timestamp: {alloc_event.timestamp}, Type: {alloc_types[alloc_event.alloc_type]}, Size: {alloc_event.size}, Address: {alloc_event.addr}, Previous timestamp: {alloc_event.prev_timestamp}\n")

                extract_junior_features(alloc_event)

        except Exception as e:
            logging.exception(f"Error processing alloc events for PID {pid}: {e}")
            stop_signal.set()

    return

def extract_leak_bytes_for_junior_features():
    """
    提取初级特征中的泄漏字节数
    """
    try:
        for pid, process_junior_features in junior_features.items():
            for epoch, features in process_junior_features.items():
                # 获取对应的LSAN结果
                lsan_result = lsan_results.get(pid, {}).get(epoch, None)
                if lsan_result:
                    features['leak_bytes'] = lsan_result.leak_bytes
                else:
                    features['leak_bytes'] = 0  # 如果没有LSAN结果，设置为0

    except Exception as e:
        logging.exception(f"Error extracting leak bytes for junior features: {e}")
        stop_signal.set()

    return

# 专门用于处理样本的线程，通过多线程来分散脚本压力
# @param thread: 本次处理的第n号线程
# @param bpf: BPF对象
# @param f: 日志文件对象
def processing_alloc_events(thread, bpf, f):
    try:
        for pid, process_junior_features in junior_features.items():
            # 根据线程号计算该线程处理的事件范围
            data_num = len(process_junior_features) / ALLOC_EVENTS_THREAD_NUM
            if thread == ALLOC_EVENTS_THREAD_NUM - 1:
                junior_features_to_process = sorted(process_junior_features.keys())[int(thread * data_num):] # 如果是最后一个线程，处理剩下所有数据
            else:
                junior_features_to_process = sorted(process_junior_features.keys())[int(thread * data_num):int((thread + 1) * data_num)]

            for epoch in junior_features_to_process:
                extract_features(pid, epoch, window_size=config.WINDOW_SIZE)
            
    except Exception as e:
        logging.exception(f"Error processing alloc events for PID {pid}: {e}")
        stop_signal.set()

    return

# trace the allocation events
def trace_alloc_events(bpf, args):
    try:
        print("Start tracing and analyzing allocation events...\n")
        logging.info("Start tracing and analyzing allocation events...\n")

        while not stop_signal.is_set():
            time.sleep(0)
            
        # main loop, print the tracing info and analyze the allocation events
        alloc_events_log_path = os.path.dirname(os.path.abspath(__file__)) + "/alloc_events/"
        if not os.path.exists(alloc_events_log_path):
            os.mkdir(alloc_events_log_path)
        alloc_events_log_filename = "alloc_events_" + datetime.now().strftime("%Y-%m-%d_%H-%M-%S") + ".txt"

        try:
            # set testbenches
            for process_i in processes.values():
                BEST_PARAMETERS['test_benches'].append(process_i['comm'])

            logging.info(f"开始处理分配事件，线程数: {RAW_DATA_THREAD_NUM}，事件总数量: {len(raw_alloc_events)}")
            print(f"开始处理分配事件，线程数: {RAW_DATA_THREAD_NUM}，事件总数量: {len(raw_alloc_events)}")
            thread_list = []
            for thread in range(RAW_DATA_THREAD_NUM):
                # 创建并启动处理线程
                processing_thread = threading.Thread(target=processing_raw_data, args=(thread, bpf))
                processing_thread.start()
                thread_list.append(processing_thread)
            for thread in thread_list:
                thread.join()

            logging.info(f"分配事件处理完成，开始单线程排序和计算leak bytes...")
            print(f"分配事件处理完成，开始单线程排序和计算leak bytes...")
            sort_alloc_events_and_calculate_leak_bytes()

            logging.info(f"排序完成，开始提取初级特征并组织数据结构，线程数: {ALLOC_EVENTS_THREAD_NUM}")
            print(f"排序完成，开始提取初级特征并组织数据结构，线程数: {ALLOC_EVENTS_THREAD_NUM}")
            thread_list = []
            with open(alloc_events_log_path + alloc_events_log_filename, "w") as f:
                for thread in range(ALLOC_EVENTS_THREAD_NUM):
                    # 创建并启动特征提取线程
                    processing_thread = threading.Thread(target=preprocessing_alloc_events, args=(thread, bpf, f))
                    processing_thread.start()
                    thread_list.append(processing_thread)
                for thread in thread_list:
                    thread.join()

            logging.info(f"初级特征及数据组织完成，开始提取初级特征中的泄漏字节数...")
            print(f"初级特征及数据组织完成，开始提取初级特征中的泄漏字节数...")
            extract_leak_bytes_for_junior_features()

            logging.info(f"泄漏字节提取完成，开始提取时序特征， 线程数: {ALLOC_EVENTS_THREAD_NUM}")
            print(f"泄漏字节提取完成，开始提取时序特征， 线程数: {ALLOC_EVENTS_THREAD_NUM}")
            thread_list = []
            for thread in range(ALLOC_EVENTS_THREAD_NUM):
                # 创建并启动特征提取线程
                processing_thread = threading.Thread(target=processing_alloc_events, args=(thread, bpf, f))
                processing_thread.start()
                thread_list.append(processing_thread)
            for thread in thread_list:
                thread.join()

            logging.info(f"时序特征提取完成，开始保存特征数据...")
            print(f"时序特征提取完成，开始保存特征数据...")
            save_features()

        except Exception as e:
            logging.exception(f"Error processing alloc events: {e}")
            stop_signal.set()

            if os.path.exists(alloc_events_log_path + log_filename):
                os.remove(alloc_events_log_path + log_filename)

            return

        # store the allocation events and the analysis results in a file
        logging.info(f"Stop Tracing and Data collected and saved to {log_filename}\n")

    except Exception as e:
        logging.exception(f"Error in trace_alloc_events: {e}")
        stop_signal.set()
        return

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

    # parse arg
    parser = argparse.ArgumentParser(description="Trace memory allocation and leaks using BPF.")
    parser.add_argument("--window-size", type=int, default=-1, help="Window size for temporal features (default: 10 seconds)")
    parser.add_argument("--random-free-n-factor", type=int, default=-1, help="Random free n factor (default: 32)")
    parser.add_argument("--milc-hmmer-ratio", type=int, default=-1, help="MILC and HMMER ratio (default: 7)")
    parser.add_argument("--trainntest-dump", action="store_true", help="Dump training and testing data to files")
    parser.add_argument("--auto-stop-trace", action="store_true", help="Automatically stop tracing after 5 seconds of no new target processes")
    args = parser.parse_args()

    if args.trainntest_dump:
        logging.info("Model training results will synchronously dumped to trainntest.log.")
        config.TRAINNTEST_DUMP = True
    # set model training parameters
    if args.window_size == -1:
        logging.info(f"Using default window size: {config.WINDOW_SIZE}")
    else:
        config.WINDOW_SIZE = args.window_size
        logging.info(f"Using customized window size: {config.WINDOW_SIZE}")
    if args.random_free_n_factor == -1:
        logging.info(f"Using default random free n factor: {config.RANDOM_FREE_N_FACTOR}")
    else:
        config.RANDOM_FREE_N_FACTOR = args.random_free_n_factor
        logging.info(f"Using customized random free n factor: {config.RANDOM_FREE_N_FACTOR}")

    # create threads for polling and tracing
    t1 = threading.Thread(target=polling_target, args=(bpf, args,))
    t2 = threading.Thread(target=trace_alloc_events, args=(bpf, args,))
    t3 = threading.Thread(target=polling_lsan_output_map, args=(bpf,))
    t4 = threading.Thread(target=perf_buffer_poll_thread, args=(bpf,))

    # start the threads
    t1.start()
    t2.start()
    t3.start()
    t4.start()

    # 注册 SIGINT 信号处理器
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
                logging.info(f"  准确率: {random_forest_model['training_info']['result']['accuracy']:.2f}")
            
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