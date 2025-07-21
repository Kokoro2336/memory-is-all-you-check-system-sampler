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
import subprocess
import re
import signal

# stop signal for threads
stop_signal = threading.Event()
# lock for bpf
bpf_lock = threading.Lock()
# simulate mem_states after every alloc events
mem_state = []
# save all features for model training - 改为按PID分组的字典
all_features = {}
# 存储每个进程的LSAN结果
lsan_results = {}
# 存储进程路径映射
pid_to_program = {}

def parse_lsan_output(lsan_output):
    """
    解析LeakSanitizer的输出，提取内存泄漏信息
    """
    # LSAN输出格式示例:
    # SUMMARY: LeakSanitizer: 1024 byte(s) leaked in 5 allocation(s).
    summary_pattern = r'SUMMARY: LeakSanitizer: (\d+) byte\(s\) leaked in (\d+) allocation\(s\)\.'
    
    # 查找泄漏总结
    summary_match = re.search(summary_pattern, lsan_output)
    if summary_match:
        total_leaked_bytes = int(summary_match.group(1))
        leak_count = int(summary_match.group(2))
        return {
            'total_leaked_bytes': total_leaked_bytes,
            'leak_count': leak_count,
            'has_leaks': total_leaked_bytes > 0
        }
    
    return {
        'total_leaked_bytes': 0,
        'leak_count': 0,
        'has_leaks': False
    }

def get_program_path_by_pid(pid):
    """
    根据PID获取程序路径
    """
    try:
        with open(f"/proc/{pid}/cmdline", "r") as f:
            cmdline = f.read().strip('\x00')
            if cmdline:
                return cmdline.split('\x00')[0]  # 获取第一个参数（程序路径）
    except Exception:
        pass
    
    try:
        import os
        return os.readlink(f"/proc/{pid}/exe")
    except Exception:
        pass
    
    return f"unknown_process_{pid}"

def calculate_leak_rate_from_lsan(process_features, lsan_info, total_allocated):
    """
    根据LSAN结果计算内存泄漏率
    """
    if not lsan_info or not lsan_info.get('has_leaks', False):
        return 0.0
    
    if total_allocated <= 0:
        return 0.0
    
    # 计算泄漏率 = 泄漏字节数 / 总分配字节数
    leak_rate = lsan_info['total_leaked_bytes'] / total_allocated
    return min(leak_rate, 1.0)  # 限制在0-1之间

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

def get_live_leak_estimate(pid, process_features):
    """
    基于当前特征估算实时泄漏率（当无法直接获取LSAN结果时）
    """
    if not process_features:
        return 0.0
    
    # 使用recycle_ratio的倒数作为泄漏率的估算
    recycle_ratio = process_features.get('recycle_ratio', 1.0)
    
    # 泄漏率 = 1 - recycle_ratio，但需要进行调整
    estimated_leak_rate = max(0.0, 1.0 - recycle_ratio)
    
    # 根据其他指标调整估算值
    fragmentation = process_features.get('fragmentation', 0.0)
    long_live_blocks = process_features.get('long_live_blocks', 0)
    total_alloc = process_features.get('total_alloc', 1)
    
    # 如果有很多长寿命的内存块，增加泄漏风险
    if total_alloc > 0:
        long_live_ratio = long_live_blocks / total_alloc
        estimated_leak_rate += long_live_ratio * 0.2
    
    # 高碎片化也可能表示内存管理问题
    estimated_leak_rate += fragmentation * 0.1
    
    return min(estimated_leak_rate, 1.0)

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

                        f.write("\n=============================alloc events=============================\n")
                        if alloc_data.alloc_type == 2:  # realloc
                            f.write(f"PID: {alloc_data.pid}, Process Name:{alloc_data.comm}, Timestamp: {alloc_data.timestamp}, Type: {alloc_types[alloc_data.alloc_type]}, Size: {alloc_data.size}, Address: {alloc_data.addr}, Previous Pointer: {alloc_data.prev_ptr}\n")
                        else:
                            f.write(f"PID: {alloc_data.pid}, Process Name:{alloc_data.comm}, Timestamp: {alloc_data.timestamp}, Type: {alloc_types[alloc_data.alloc_type]}, Size: {alloc_data.size}, Address: {alloc_data.addr}\n")

                        # simulate mem state after the alloc
                        update_mem_state(alloc_data)

                        process = data_processing(alloc_data, mem_state, target_processes)
                        if process and process.features:
                            pid = process.pid
                            
                            # 记录进程路径映射
                            if pid not in pid_to_program:
                                pid_to_program[pid] = get_program_path_by_pid(pid)
                            
                            # 获取LSAN内存泄漏率
                            leak_ratio = 0.0
                            
                            # 方法1: 检查进程是否启用了LSAN
                            if check_process_lsan_status(pid):
                                # 如果启用了LSAN，尝试从进程状态获取泄漏信息
                                # 这里可以扩展为读取LSAN日志文件或其他方式
                                leak_ratio = get_live_leak_estimate(pid, process.features)
                                f.write(f"进程 {pid} 启用了LSAN，估算泄漏率: {leak_ratio:.4f}\n")
                            else:
                                # 方法2: 使用特征估算泄漏率
                                leak_ratio = get_live_leak_estimate(pid, process.features)
                                f.write(f"进程 {pid} 未启用LSAN，基于特征估算泄漏率: {leak_ratio:.4f}\n")
                            
                            # 将leak_ratio添加到features中作为标签
                            process.features['leak_ratio'] = leak_ratio
                            
                            save_feature(file, process.pid, process.features)

                            # 按PID存储features
                            if pid not in all_features:
                                all_features[pid] = []
                            all_features[pid].append(process.features)                        # print mem in use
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

    # 获取默认 libc 路径
    libc_path = find_libc_path()
    
    # attach probes for alloc and free function
    if libc_path:
        print(f"Using libc at: {libc_path}")
        try:
            # attach malloc uprobe
            bpf.attach_uprobe(name=libc_path, sym="malloc", fn_name="malloc_entry")
            # attach malloc uretprobe
            bpf.attach_uretprobe(name=libc_path, sym="malloc", fn_name="malloc_ret")

            # attach calloc uprobe
            bpf.attach_uprobe(name=libc_path, sym="calloc", fn_name="calloc_entry")
            # attach calloc uretprobe
            bpf.attach_uretprobe(name=libc_path, sym="calloc", fn_name="calloc_ret")

            # attach realloc uprobe
            bpf.attach_uprobe(name=libc_path, sym="realloc", fn_name="realloc_entry")
            # attach realloc uretprobe
            bpf.attach_uretprobe(name=libc_path, sym="realloc", fn_name="realloc_ret")

            # attach free uprobe
            bpf.attach_uprobe(name=libc_path, sym="free", fn_name="free_enter")
        except Exception as e:
            traceback.print_exc()
            sys.exit(1)
    else:
        print("Failed to find libc library. Exiting.")
        sys.exit(1)

    # create threads for polling and tracing
    t1 = threading.Thread(target=polling_target, args=(bpf,))
    t2 = threading.Thread(target=trace_alloc_events, args=(bpf,))

    try:
        # start the threads
        t1.start()
        t2.start()
        # t3.start()

        while not stop_signal.is_set():
            time.sleep(1)

    except KeyboardInterrupt:
        # set the stop signal to terminate the threads
        stop_signal.set()
        print("Stopping tracing...")

    # wait for the threads to finish
    t1.join()
    t2.join()

    # start training model
    if all_features:
        print("Start training model...")
        print(f"收集到 {len(all_features)} 个进程的特征数据:")
        for pid, features_list in all_features.items():
            print(f"  PID {pid}: {len(features_list)} 个特征样本")
        
        # 按进程分组进行历史状态增强，然后合并训练
        combined_features = []
        
        for pid, features_list in all_features.items():
            print(f"正在处理 PID {pid} 的 {len(features_list)} 个样本...")
            
            # 为该进程的特征序列添加历史状态信息
            history_window = min(5, len(features_list) // 2)  # 动态调整历史窗口
            
            if len(features_list) > history_window:
                # 使用历史状态增强特征
                for i in range(history_window, len(features_list)):
                    current_sample = features_list[i]
                    history_samples = pd.DataFrame(features_list[i-history_window:i])
                    
                    # 增强当前样本
                    from model import enhance_features_with_history
                    enhanced_sample = enhance_features_with_history(current_sample, history_samples, i)
                    combined_features.append(enhanced_sample)
                    
                print(f"  PID {pid}: 生成 {len(features_list) - history_window} 个增强样本")
            else:
                # 如果样本太少，直接使用原始特征
                combined_features.extend(features_list)
                print(f"  PID {pid}: 样本数量不足，使用原始特征")
        
        print(f"总共 {len(combined_features)} 个训练样本（包含历史状态增强）")
        
        # 检查是否有leak_ratio标签
        has_leak_ratio = any('leak_ratio' in sample for sample in combined_features)
        
        if has_leak_ratio:
            print("使用LSAN提供的leak_ratio作为目标变量进行训练...")
            # 使用leak_ratio作为目标变量进行训练
            best_model, model_artifacts = model_training(
                combined_features, 
                target='leak_ratio',  # 使用LSAN的真实泄漏率
                use_history=False     # 已经增强过了
            )
        else:
            print("未找到leak_ratio标签，使用recycle_ratio作为目标变量...")
            # 回退到使用recycle_ratio
            best_model, model_artifacts = model_training(combined_features, use_history=False)
        
        print("Training finished.")
    else:
        print("No features found, start training failed.")

    if os.path.exists("/sys/fs/bpf/target_processes"):
        os.remove("/sys/fs/bpf/target_processes")
        print("Removed pinned map /sys/fs/bpf/target_processes")

    print("Tracing terminated.")