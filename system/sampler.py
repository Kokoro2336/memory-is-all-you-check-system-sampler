from bcc import BPF
from dataproc import *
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

# stop signal for threads
stop_signal = threading.Event()
# lock for bpf
bpf_lock = threading.Lock()
# simulate mem_states after every alloc events
mem_state = []
# load model artifacts
model_artifacts = load_temporal_model(ARTIFACTS_PATH)

# create lsan output fifo
def create_lsan_output_fifo():
    """创建命名管道用于 LeakSanitizer 输出"""
    fifo_path = "/tmp/lsan_output_fifo"
    
    # 如果 FIFO 已存在，先删除它
    if os.path.exists(fifo_path):
        print(f"FIFO already exists at {fifo_path}, removing it.")
        os.remove(fifo_path)

    # 创建 FIFO
    try:
        os.mkfifo(fifo_path)
        print(f"Created FIFO at {fifo_path}")
    except OSError as e:    
        if e.errno == os.errno.EEXIST:
            print(f"FIFO already exists at {fifo_path}, continuing.")
        else:
            print(f"Failed to create FIFO at {fifo_path}: {e}")
            sys.exit(1)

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

        # main loop, print the tracing info and analyze the allocation events
        log_path = os.path.dirname(os.path.abspath(__file__)) + "/log/"
        if not os.path.exists(log_path):
            os.mkdir(log_path)
        log_filename = "alloc_events_" + datetime.now().strftime("%Y-%m-%d_%H-%M-%S") + ".txt"

        features_path = os.path.dirname(os.path.abspath(__file__)) + "/features/"
        if not os.path.exists(features_path):
            os.mkdir(features_path)
        features_filename = "features_" + datetime.now().strftime("%Y-%m-%d_%H-%M-%S") + ".txt"

        try:
            with open(log_path + log_filename, "w") as f, open(features_path + features_filename, "w") as file:
                
                processed_events = []
                while not stop_signal.is_set():

                    # TODO: machine learning analysis, maybe another new thread

                    with bpf_lock:
                        # get trace table
                        new_events = []
                        for key, value in bpf.get_table("alloc_events").items():
                            if value not in processed_events:
                                new_events.append((key.value, value))
                                processed_events.append((key.value, value))

                        sorted_new_events = sorted(new_events, key=lambda x: x[1].timestamp)
                        target_processes = bpf.get_table("target_processes")

                        for item in sorted_new_events:
                            key = item[0]
                            alloc_data = item[1]

                            f.write("\n=============================alloc events=============================\n")
                            if alloc_data.alloc_type == 2:  # realloc
                                f.write(f"PID: {alloc_data.pid}, Process Name:{alloc_data.comm}, Timestamp: {alloc_data.timestamp}, Type: {alloc_types[alloc_data.alloc_type]}, Size: {alloc_data.size}, Address: {alloc_data.addr}, Previous Pointer: {alloc_data.prev_ptr}\n")
                            else:
                                f.write(f"PID: {alloc_data.pid}, Process Name:{alloc_data.comm}, Timestamp: {alloc_data.timestamp}, Type: {alloc_types[alloc_data.alloc_type]}, Size: {alloc_data.size}, Address: {alloc_data.addr}\n")

                            # print mem in use
                            f.write("\n------------------------------mem in use------------------------------\n")
                            for mem_block in mem_state:
                                f.write(f"PID: {mem_block.pid}, Process Name:{mem_block.process_name}, Timestamp: {mem_block.timestamp}, Size: {mem_block.size}, Address: {mem_block.addr}\n")

                            # simulate mem state after the alloc
                            update_mem_state(alloc_data)
                            
                            # 使用新的时序特征提取架构
                            # 创建 AllocEvent 对象
                            alloc_event = AllocEvent(
                                pid=alloc_data.pid,
                                timestamp=alloc_data.timestamp,
                                addr=alloc_data.addr,
                                size=alloc_data.size,
                                is_alloc=alloc_data.op_type == 1,
                                call_stack=getattr(alloc_data, 'call_stack', '')
                            )
                            
                            # 调用新的特征提取函数
                            features = extract_features_from_event(alloc_event, mem_state)
                            
                            if features:
                                # 使用时序模型进行预测
                                if model_artifacts:
                                    try:
                                        prediction = predict_allocation_site_leak(
                                            model_artifacts, 
                                            alloc_data.pid, 
                                            alloc_data.addr
                                        )
                                        
                                        if prediction is not None:
                                            f.write(f"内存泄漏预测概率: {prediction:.4f}\n")
                                            
                                            # 如果预测值超过阈值，记录警告
                                            if prediction > 0.5:  # 可调整的阈值
                                                print(f"⚠️  PID {alloc_data.pid} Addr {alloc_data.addr:x} 内存泄漏风险较高: {prediction:.4f}")
                                                f.write(f"⚠️  内存泄漏警告: 地址 {alloc_data.addr:x} 风险值 {prediction:.4f}\n")
                                        else:
                                            f.write("预测失败: 数据不足或模型错误\n")
                                    except Exception as e:
                                        f.write(f"预测失败: {str(e)}\n")
                            
                            # TODO: if mem leak found, then send signal to the target process

                    time.sleep(1)  # sleep for 1s before polling again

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

if __name__ == "__main__":
    # ensure BPF filesystem is mounted and create/pin the map
    mount_bpf_filesystem()
    # create lsan output fifo
    create_lsan_output_fifo()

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

    if os.path.exists("/sys/fs/bpf/target_processes"):
        os.remove("/sys/fs/bpf/target_processes")
        print("Removed pinned map /sys/fs/bpf/target_processes")
    if os.path.exists("/tmp/lsan_output_fifo"):
        os.remove("/tmp/lsan_output_fifo")
        print("Removed lsan output fifo /tmp/lsan_output_fifo")

    print("Tracing terminated.")