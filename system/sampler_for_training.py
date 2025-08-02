from bcc import BPF
from mlma import *
from model import *
import ctypes
import bcc
import os
import sys
import time
from datetime import datetime
from config import *
import threading
import traceback
import pandas as pd
import re

# stop signal for threads
stop_signal = threading.Event()
# lock for bpf
bpf_lock = threading.Lock()
# simulate mem_states after every alloc events
mem_state = []
# lock for lsan_results
lsan_results_lock = threading.Lock()

class LSANResult:
    def __init__(self, key, result):
        self.pid = result.pid  # 进程ID
        self.timestamp = key.value  # 时间戳
        self.leak_bytes = result.leak_bytes  # 泄漏的字节数

    def __repr__(self):
        return f"LSANResult(pid={self.pid}, leak_bytes={self.leak_bytes}, processed={self.processed})"

def polling_lsan_output_map(bpf):
    """轮询LSAN输出BPF map，解析泄漏信息"""
    try:
        while not stop_signal.is_set():
            with lsan_results_lock:
                # 获取lsan_output map
                try:
                    lsan_map = bpf["lsan_output"]
                    
                    # 遍历BPF map中的所有条目
                    for key, result in lsan_map.items():
                        try:
                            # 检查是否已处理
                            if result.processed == 0:  # 未处理
                                # 添加到结果字典
                                if result.pid not in lsan_results.keys():
                                    lsan_results[result.pid] = []
                                lsan_result = LSANResult(key, result)
                                lsan_results[result.pid].append(lsan_result)
                                # resort the results by timestamp
                                lsan_results[result.pid].sort(key=lambda x: x.timestamp)
                                
                                # 记录LSAN检测结果用于监督学习
                                record_lsan_detection(result.pid, key.value, result.leak_bytes)
                                
                                # 标记为已处理
                                result.processed = 1
                                lsan_map[key] = result
                                
                                print(f"LSAN result processed: PID={result.pid}, leak_bytes={result.leak_bytes}")

                            # 训练模型
                                
                        except Exception as e:
                            print(f"Error processing LSAN map entry: {e}")
                            continue
                            
                except Exception as e:
                    print(f"Error accessing lsan_output map: {e}")
            
            time.sleep(1)  # 避免过于频繁的轮询
            
    except Exception as e:
        print(f"Error in LSAN polling: {e}")
        traceback.print_exc()
        stop_signal.set()

    exit(0)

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
    
    print("LSAN environment configured:")
    print(f"LSAN_OPTIONS: {os.environ['LSAN_OPTIONS']}")
    print(f"ASAN_OPTIONS: {os.environ['ASAN_OPTIONS']}")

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
    try:
        new_added_list = []
        while not stop_signal.is_set():
            with bpf_lock:
                target_processes = bpf.get_table("target_processes")
                for process in target_processes.keys():
                    if process.value not in new_added_list:
                        new_added_list.append(process.value)
                        print(f"New target process added: PID = {process.value}")

            time.sleep(1)  # sleep for 1s before polling again

    except Exception as e:
        traceback.print_exc()
        stop_signal.set()

    print(f"total target processes: {len(new_added_list)}")
    exit(0)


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
        print(f"Map already exists at {map_path}")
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
        
        print(f"Successfully pinned map at {map_path}")
        
        # 设置权限
        os.chmod(map_path, 0o666)
        
    except Exception as e:
        traceback.print_exc()
        # 回退到使用 bpftool
        os.system("sudo bpftool map create /sys/fs/bpf/target_processes " +
                  "type hash key 8 value 4 entries 64 name target_processes")
        os.system("sudo chmod 666 /sys/fs/bpf/target_processes")

def create_and_pin_lsan_map(bpf):
    """创建并固定 lsan_output map"""
    map_path = "/sys/fs/bpf/lsan_output"
    
    # 如果 map 已存在，直接返回
    if os.path.exists(map_path):
        print(f"LSAN Map already exists at {map_path}")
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
        
        print(f"Successfully pinned LSAN map at {map_path}")
        
        # 设置权限
        os.chmod(map_path, 0o666)
        
    except Exception as e:
        print(f"Failed to pin LSAN map: {e}")
        # 回退到使用 bpftool
        os.system("sudo bpftool map create /sys/fs/bpf/lsan_output " +
                  "type hash key 8 value 24 entries 1024 name lsan_output")
        os.system("sudo chmod 666 /sys/fs/bpf/lsan_output")

def create_and_pin_latest_alloc_map(bpf):
    """创建并固定 latest_alloc map"""
    map_path = "/sys/fs/bpf/latest_alloc"
    
    # 如果 map 已存在，直接返回
    if os.path.exists(map_path):
        print(f"Latest alloc Map already exists at {map_path}")
        return
    
    # 获取 map 的文件描述符
    try:
        # 从 BCC 获取 map 对象
        latest_alloc_map = bpf["latest_alloc"]
        map_fd = latest_alloc_map.map_fd
        
        # 固定 map 到文件系统
        ret = bcc.lib.bpf_obj_pin(map_fd, map_path.encode())
        if ret != 0:
            raise RuntimeError(f"Failed to pin latest_alloc map: {ctypes.get_errno()}")
        
        print(f"Successfully pinned latest_alloc map at {map_path}")
        
        # 设置权限
        os.chmod(map_path, 0o666)
        
    except Exception as e:
        print(f"Failed to pin latest_alloc map: {e}")
        # 回退到使用 bpftool
        os.system("sudo bpftool map create /sys/fs/bpf/latest_alloc " +
                  "type hash key 8 value 32 entries 4096 name latest_alloc")
        os.system("sudo chmod 666 /sys/fs/bpf/latest_alloc")

def create_and_pin_lsan_running_state_map(bpf):
    """创建并固定 lsan_running_state map"""
    map_path = "/sys/fs/bpf/lsan_running_state"
    
    # 如果 map 已存在，直接返回
    if os.path.exists(map_path):
        print(f"LSAN running state Map already exists at {map_path}")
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
        
        print(f"Successfully pinned lsan_running_state map at {map_path}")
        
        # 设置权限
        os.chmod(map_path, 0o666)
        
    except Exception as e:
        print(f"Failed to pin lsan_running_state map: {e}")
        # 回退到使用 bpftool
        os.system("sudo bpftool map create /sys/fs/bpf/lsan_running_state " +
                  "type hash key 8 value 4 entries 1024 name lsan_running_state")
        os.system("sudo chmod 666 /sys/fs/bpf/lsan_running_state")

def create_and_pin_signal_sent_flag_map(bpf):
    """创建并固定 signal_sent_flag map"""
    map_path = "/sys/fs/bpf/signal_sent_flag"
    
    # 如果 map 已存在，直接返回
    if os.path.exists(map_path):
        print(f"Signal sent flag Map already exists at {map_path}")
        return
    
    # 获取 map 的文件描述符
    try:
        # 从 BCC 获取 map 对象
        signal_sent_flag_map = bpf["signal_sent_flag"]
        map_fd = signal_sent_flag_map.map_fd
        
        # 固定 map 到文件系统
        ret = bcc.lib.bpf_obj_pin(map_fd, map_path.encode())
        if ret != 0:
            raise RuntimeError(f"Failed to pin signal_sent_flag map: {ctypes.get_errno()}")
        
        print(f"Successfully pinned signal_sent_flag map at {map_path}")
        
        # 设置权限
        os.chmod(map_path, 0o666)
        
    except Exception as e:
        print(f"Failed to pin signal_sent_flag map: {e}")
        # 回退到使用 bpftool
        os.system("sudo bpftool map create /sys/fs/bpf/signal_sent_flag " +
                  "type hash key 8 value 4 entries 1024 name signal_sent_flag")
        os.system("sudo chmod 666 /sys/fs/bpf/signal_sent_flag")

class MemBlock:
    def __init__(self, pid, process_name, size, timestamp, addr):
        self.pid = pid                      # Process ID
        self.process_name = process_name    # Process name
        self.size = size                    # Size of the allocation
        self.timestamp = timestamp          # Timestamp of the event
        self.addr = addr                    # Address of the allocated memory

    def __repr__(self):
        return f"pid: {self.pid}, size: {self.size}, timestamp: {self.timestamp}, addr: {self.addr}\n"

# update mem state after every alloc event.
def update_mem_state(alloc_data):

    if int(alloc_data.alloc_type) == FREE:
        for mem_block in mem_state:
            if mem_block.addr == alloc_data.addr:
                mem_state.remove(mem_block)
                break
    
    elif int(alloc_data.alloc_type) == REALLOC:
        for mem_block in mem_state:
            if mem_block.addr == alloc_data.prev_ptr:
                mem_state.remove(mem_block)
                mem_block = MemBlock(alloc_data.pid, alloc_data.comm, alloc_data.size, alloc_data.timestamp, alloc_data.addr)
                mem_state.append(mem_block)
                break

    else:
        mem_block = MemBlock(alloc_data.pid, alloc_data.comm, alloc_data.size, alloc_data.timestamp, alloc_data.addr)
        mem_state.append(mem_block)

# trace the allocation events
def trace_alloc_events(bpf):
    try:
        print("Start tracing and analyzing allocation events...\n")

        while not stop_signal.is_set():

            # TODO: machine learning analysis, maybe another new thread

            time.sleep(1)  # sleep for 1s before polling again

        # main loop, print the tracing info and analyze the allocation events
        log_path = os.path.dirname(os.path.abspath(__file__)) + "/log/"
        if not os.path.exists(log_path):
            os.mkdir(log_path)
        log_filename = "alloc_events_" + datetime.now().strftime("%Y-%m-%d_%H-%M-%S") + ".txt"

        features_path = os.path.dirname(os.path.abspath(__file__)) + "/features/"
        if not os.path.exists(features_path):
            os.mkdir(features_path)
        features_filename = "features_" + datetime.now().strftime("%Y-%m-%d_%H-%M-%S") + ".txt"

        with open(log_path + log_filename, "w") as f, open(features_path + features_filename, "w") as file:
            with bpf_lock:
                # get trace table
                alloc_events = []
                for key, value in bpf.get_table("alloc_events").items():
                    alloc_events.append((key.value, value))

                sorted_alloc_events = sorted(alloc_events, key=lambda x: x[1].timestamp)
                target_processes = bpf.get_table("target_processes")

                try:
                    for item in sorted_alloc_events:
                        key = item[0]
                        alloc_data = item[1]
                        pid = alloc_data.pid

                        f.write("\n=============================alloc events=============================\n")
                        if alloc_data.alloc_type == 2:  # realloc
                            f.write(f"PID: {alloc_data.pid}, Process Name:{alloc_data.comm}, Timestamp: {alloc_data.timestamp}, Type: {alloc_types[alloc_data.alloc_type]}, Size: {alloc_data.size}, Address: {alloc_data.addr}, Previous Pointer: {alloc_data.prev_ptr}\n")
                        else:
                            f.write(f"PID: {alloc_data.pid}, Process Name:{alloc_data.comm}, Timestamp: {alloc_data.timestamp}, Type: {alloc_types[alloc_data.alloc_type]}, Size: {alloc_data.size}, Address: {alloc_data.addr}\n")

                        # simulate mem state after the alloc
                        update_mem_state(alloc_data)

                        # 如果alloc_event的timestamp有LSAN结果，获取LSAN结果并且训练模型
                        with lsan_results_lock:
                            leak_bytes = 0
                            if pid in lsan_results.keys():
                                lsan_result_list = [lsan_result for lsan_result in lsan_results[pid] if lsan_result.timestamp == alloc_data.timestamp]
                                if len(lsan_result_list) != 0:
                                    lsan_result = lsan_result_list[0]
                                    leak_bytes = lsan_result.leak_bytes

                        # 使用新的时序特征提取架构
                        # 创建 AllocEvent 对象
                        alloc_event = AllocEvent(
                            pid=alloc_data.pid,
                            timestamp=alloc_data.timestamp,
                            addr=alloc_data.addr,
                            size=alloc_data.size,
                            is_alloc=alloc_data.alloc_type == 1,
                            call_stack=getattr(alloc_data, 'call_stack', ''),
                            leak_bytes=leak_bytes
                        )
                        
                        # 调用新的特征提取函数
                        features = extract_features_from_event(alloc_event, mem_state)
                        
                        if features:
                            save_feature(file, alloc_data.pid, features)

                        f.write("\n------------------------------mem in use------------------------------\n")
                        for mem_block in mem_state:
                            f.write(f"PID: {mem_block.pid}, Process Name:{mem_block.process_name}, Timestamp: {mem_block.timestamp}, Size: {mem_block.size}, Address: {mem_block.addr}\n")

                except Exception as e:
                    traceback.print_exc()
                    stop_signal.set()

                    if os.path.exists(log_path + log_filename):
                        os.remove(log_path + log_filename)
                    if os.path.exists(features_path + features_filename):
                        os.remove(features_path + features_filename)

                    exit(0)
        # store the allocation events and the analysis results in a file
        print(f"Stop Tracing and Data collected and saved to {log_filename}\n")
        # change the mode and owner of features file
        os.system(f"sudo chmod 666 {features_path + features_filename}")
        os.system(f"sudo chown Kokoro2336 {features_path + features_filename}")

    except Exception as e:
        traceback.print_exc()
        stop_signal.set()
        exit(0)

    exit(0)

if __name__ == "__main__":
    # 设置LSAN环境变量
    setup_lsan_environment()
    
    # ensure BPF filesystem is mounted and create/pin the map
    mount_bpf_filesystem()

    bpf = BPF(src_file="sampler.bpf.c")

    create_and_pin_map(bpf)
    create_and_pin_lsan_map(bpf)
    create_and_pin_latest_alloc_map(bpf)
    create_and_pin_lsan_running_state_map(bpf)
    create_and_pin_signal_sent_flag_map(bpf)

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
        print(f"Using LSAN intercepted functions from: {lsan_path}")
    elif libc_path:
        target_lib = libc_path
        malloc_sym = "malloc"
        calloc_sym = "calloc"
        realloc_sym = "realloc"
        free_sym = "free"
        print(f"Using standard libc functions from: {libc_path}")
    else:
        print("Failed to find either LSAN or libc library. Exiting.")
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
        
        print(f"Successfully attached probes to {target_lib}")
    except Exception as e:
        print(f"Failed to attach probes to {target_lib}: {e}")
        traceback.print_exc()
        sys.exit(1)

    # create threads for polling and tracing
    t1 = threading.Thread(target=polling_target, args=(bpf,))
    t2 = threading.Thread(target=trace_alloc_events, args=(bpf,))
    t3 = threading.Thread(target=polling_lsan_output_map, args=(bpf,))

    try:
        # start the threads
        t1.start()
        t2.start()
        t3.start()
        bpf.trace_print(fmt="[{0}] {1}: {5}")

        # while not stop_signal.is_set():
        #     time.sleep(1)

    except KeyboardInterrupt:
        # set the stop signal to terminate the threads
        stop_signal.set()
        print("Stopping tracing...")

    # wait for the threads to finish
    t1.join()
    t2.join()
    t3.join()

    # 启动模型训练
    if final_features:
        print("="*60)
        print("开始模型训练...")
        print(f"收集到 {len(final_features)} 个进程的时序特征数据:")
        for pid, sites in final_features.items():
            total_epochs = sum(len(epochs) for epochs in sites.values())
            print(f"  PID {pid}: {len(sites)} 个allocation sites, 总共 {total_epochs} 个时序样本")
        
        # 检查是否有LSAN检测结果
        if lsan_detection_timestamps:
            print("\n基于LSAN检测结果进行监督学习训练...")
            print(f"发现 {len(lsan_detection_timestamps)} 个进程的LSAN检测记录:")
            for pid, detections in lsan_detection_timestamps.items():
                print(f"  PID {pid}: {len(detections)} 次LSAN检测")
            
            # 生成监督学习训练数据
            lsan_training_samples = prepare_lsan_supervised_training_data(time_window_seconds=60)
            
            if lsan_training_samples:
                print(f"\n成功生成 {len(lsan_training_samples)} 个监督学习训练样本")
                
                # 训练基于LSAN标签的模型
                print("开始训练基于LSAN标签的监督学习模型...")
                try:
                    # 导入并调用新的监督学习训练函数
                    from model import train_lsan_supervised_model
                    
                    # 训练回归模型（预测泄漏字节数）
                    regression_model = train_lsan_supervised_model(
                        lsan_training_samples, 
                        test_size=0.2, 
                        model_type='regression'
                    )
                    
                    # 训练分类模型（预测是否泄漏）
                    classification_model = train_lsan_supervised_model(
                        lsan_training_samples, 
                        test_size=0.2, 
                        model_type='classification'
                    )
                    
                    if regression_model:
                        print("✓ 回归模型训练成功")
                        print(f"  特征数量: {regression_model['training_info']['n_features']}")
                        print(f"  R²得分: {regression_model['evaluation_metrics'].get('r2', 'N/A'):.4f}")
                    
                    if classification_model:
                        print("✓ 分类模型训练成功")
                        print(f"  准确率: {classification_model['evaluation_metrics'].get('accuracy', 'N/A'):.4f}")
                    
                    print("监督学习模型训练完成")
                    
                except Exception as e:
                    print(f"监督学习模型训练失败: {e}")
                    import traceback
                    traceback.print_exc()
            else:
                print("无法生成监督学习训练样本")
        
        # 原有的时序模型训练
        print("\n使用时序预测模型进行训练...")
        model_artifacts = train_temporal_leak_model(
            window_size=5,          # 历史窗口大小
            prediction_horizon=1,   # 预测下一个epoch
            test_size=0.2,          # 测试集比例
            auto_mode=True          # 自动模式
        )
        
        if model_artifacts:
            print("时序模型训练完成！")
            print(f"训练样本数: {model_artifacts.get('training_samples_count', 'unknown')}")
            print(f"测试样本数: {model_artifacts.get('test_samples_count', 'unknown')}")
            print(f"窗口大小: {model_artifacts.get('window_size', 'unknown')}")
            print(f"特征数量: {len(model_artifacts.get('feature_names', []))}")
        else:
            print("时序模型训练失败!")
        
        print("="*60)
        print("所有模型训练完成.")
    else:
        print("No temporal features found, start training failed.")

    if os.path.exists("/sys/fs/bpf/target_processes"):
        os.remove("/sys/fs/bpf/target_processes")
        print("Removed pinned map /sys/fs/bpf/target_processes")
    if os.path.exists("/sys/fs/bpf/lsan_output"):
        os.remove("/sys/fs/bpf/lsan_output")
        print("Removed pinned map /sys/fs/bpf/lsan_output")
    if os.path.exists("/sys/fs/bpf/latest_alloc"):
        os.remove("/sys/fs/bpf/latest_alloc")
        print("Removed pinned map /sys/fs/bpf/latest_alloc")
    if os.path.exists("/sys/fs/bpf/lsan_running_state"):
        os.remove("/sys/fs/bpf/lsan_running_state")
        print("Removed pinned map /sys/fs/bpf/lsan_running_state")
    if os.path.exists("/sys/fs/bpf/signal_sent_flag"):
        os.remove("/sys/fs/bpf/signal_sent_flag")
        print("Removed pinned map /sys/fs/bpf/signal_sent_flag")

    print("Tracing terminated.")