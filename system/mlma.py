import datetime
import time
import numpy as np
import pandas as pd
import os
import traceback
import ctypes
from config import *

"""
Machine Learning Memory Analyzer

analyze memory problem based on machine learning.
"""

processes = {}
all_features = {}

class AllocEvent:
    def zero_init(self):
        self.pid = 0
        self.timestamp = 0
        self.alloc_type = 0
        self.addr = 0
        self.size = 0
        self.prev_ptr = 0

        return self

# # this is a zero-init global instance
# ALLOC_EVENT_ZERO = AllocEvent().zero_init()

class State:
    def __init__(self, alloc_event: AllocEvent, mem_state):
        self.pid = alloc_event.pid
        self.alloc_event = alloc_event
        self.mem_in_use = mem_state
        self.features = None

        # 确保进程存在
        if self.pid not in processes:
            processes[self.pid] = Process(self.pid)

        # find previous alloc event(excluding free())
        self.prev_alloc = None
        for state in reversed(processes[self.pid].states):
            if state.alloc_event.alloc_type != FREE:
                self.prev_alloc = state.alloc_event
                break

        # if the alloc type == free or realloc, then get the previous alloc event.
        self.paired_alloc = None
        
        if alloc_event.alloc_type == FREE:
            # 对于 FREE，寻找相同地址的分配事件
            for state in reversed(processes[self.pid].states):
                if (state.alloc_event.alloc_type != FREE and 
                    alloc_event.addr == state.alloc_event.addr):
                    self.paired_alloc = state.alloc_event
                    break
                    
        elif alloc_event.alloc_type == REALLOC:
            # 对于 REALLOC，只有当 prev_ptr 不为 NULL 时才寻找配对
            if alloc_event.prev_ptr != 0:  # 检查是否为 NULL
                for state in reversed(processes[self.pid].states):
                    if (state.alloc_event.alloc_type != FREE and 
                        alloc_event.prev_ptr == state.alloc_event.addr):
                        self.paired_alloc = state.alloc_event
                        break
            # 如果 prev_ptr 为 NULL，paired_alloc 保持为 None，表示这是 realloc(NULL, size)

class Process:
    def __init__(self, pid):
        self.pid = pid
        self.total_allocs = 0
        self.total_frees = 0
        self.max_size = 0
        self.start_timestamp = 0
        self.max_alloc_size = 0
        self.avg_alloc_size = 0
        self.recycle_ratio = 0
        self.leak_ratio = 0
        self.states = []
        self.run_time = 0
        self.is_end = 0
        self.features = None

    def __repr__(self):
        return f"pid: {self.pid}, total_allocs: {self.total_allocs}, total_frees: {self.total_frees}, max_size: {self.max_size}, start_timestamp: {self.start_timestamp}, max_alloc_size: {self.max_alloc_size}, avg_alloc_size: {self.avg_alloc_size}, recycle_ratio: {self.recycle_ratio}, states: {len(self.states)}, run_time: {self.run_time}, is_end: {self.is_end}"

# extract features of the current state
def extract_features(process: Process):
    features = {}

    state: State = process.states[-1]
    alloc_event = state.alloc_event
    mem_in_use = state.mem_in_use
    pid = alloc_event.pid
    process: Process = processes[pid]

    # current alloc event
    features["event_timestamp"] = alloc_event.timestamp
    features["type"] = alloc_event.alloc_type
    features["addr"] = alloc_event.addr
        
    if alloc_event.alloc_type == FREE:
        if state.paired_alloc is not None:
            features["size"] = state.paired_alloc.size
        else:
            features["size"] = 0  # 如果没有配对的分配事件，设为0
    else:
        features["size"] = alloc_event.size

    features["alloc_free_latency"] = 0
    if alloc_event.alloc_type == FREE and state.paired_alloc is not None:
        features["alloc_free_latency"] = alloc_event.timestamp - state.paired_alloc.timestamp

    # process state
    features["total_alloc"] = process.total_allocs
    
    # 计算频率，避免除零错误
    time_diff = process.run_time - process.start_timestamp
    if time_diff > 0:
        features["frequency"] = float(process.total_allocs / (time_diff / 1000_000)) # milli sec accuracy
    else:
        features["frequency"] = 0.0
    
    features["max_alloc_size"] = process.max_alloc_size
    features["avg_alloc_size"] = process.avg_alloc_size
    
    # 计算分配/释放比率，避免除零错误
    if process.total_allocs > 0:
        features["alloc_free_ratio"] = float(process.total_frees / process.total_allocs)
    else:
        features["alloc_free_ratio"] = 0.0
        
    # 修正碎片化计算：使用实际内存使用量与理论最大连续块的比率
    if process.max_alloc_size > 0:
        # 碎片化 = 1 - (实际最大内存使用量 / (单次最大分配 * 分配次数))
        theoretical_max = process.max_alloc_size * process.total_allocs
        if theoretical_max > 0:
            features["fragmentation"] = 1.0 - float(process.max_size / theoretical_max)
        else:
            features["fragmentation"] = 0.0
    else:
        features["fragmentation"] = 0.0
        
    # 内存利用率：进程最大内存使用量相对于系统总内存的比例
    try:
        total_memory = os.sysconf('SC_PAGE_SIZE') * os.sysconf('SC_PHYS_PAGES')
        if total_memory > 0:
            features["max_mem_utilization"] = float(process.max_size / total_memory)
        else:
            features["max_mem_utilization"] = 0.0
    except (OSError, ValueError):
        features["max_mem_utilization"] = 0.0
        
    features["recycle_ratio"] = process.recycle_ratio
    features["leak_ratio"] = process.leak_ratio

    latest_alloc = state.alloc_event
    latest_alloc_prev = state.prev_alloc
    features["mem_usage_growth"] = 0.0
    if latest_alloc_prev is not None:
        time_diff = latest_alloc.timestamp - latest_alloc_prev.timestamp
        if time_diff > 0:
            size_diff = latest_alloc.size - latest_alloc_prev.size
            features["mem_usage_growth"] = float(size_diff / (time_diff / 1000_000))  # bytes/ms
        else:
            features["mem_usage_growth"] = 0.0

    # long live blocks - 存活时间超过进程运行时间70%的内存块
    process_runtime = process.run_time - process.start_timestamp
    long_live_threshold = process_runtime * 0.7 if process_runtime > 0 else 0
    
    long_live_blocks = 0
    for mem in mem_in_use:
        if mem.pid == pid:
            mem_lifetime = process.run_time - mem.timestamp
            if mem_lifetime > long_live_threshold:
                long_live_blocks += 1
    
    features["long_live_blocks"] = long_live_blocks

    # mem size std
    mem_array = [mem.size for mem in mem_in_use if mem.pid == pid]
    features["mem_usage_std"] = 0
    if len(mem_array) > 1:
        mem_size_data = np.array(mem_array)
        features["mem_usage_std"] = np.std(mem_size_data)

    # large_block_retention - 大块内存的长期保留率
    large_block_count = 0
    
    for state in process.states:
        if state.alloc_event.size >= LARGE_BLOCK_THRESHOLD:
            large_block_count += 1

    if large_block_count > 0:
        features["large_block_retention"] = float(long_live_blocks / large_block_count)
    else:
        features["large_block_retention"] = 0.0

    return features

# initialize or update the process data
def data_processing(alloc_event, mem_state, target_processes, leak_bytes=-1):
    # 输入验证
    if not alloc_event or not hasattr(alloc_event, 'pid'):
        return None
        
    pid = alloc_event.pid
    if pid <= 0:  # 无效的 PID
        return None
        
    process_info = None
    for pid_key, process_i in target_processes.items():
        if pid == pid_key.value:
            process_info = process_i
            break
    
    if process_info is None:
        return None  # 不是目标进程

    if pid not in processes.keys():
        processes[pid] = Process(pid)

    process = processes[pid]

    try:
        state = State(alloc_event, mem_state)
        process.states.append(state)
    except Exception as e:
        print(f"Error creating state for PID {pid}: {e}")
        return None
        
    # allocs & frees counts
    if alloc_event.alloc_type == FREE:
        process.total_frees += 1
    else:
        process.total_allocs += 1

    process.start_timestamp = process_info.start_timestamp

    # avg_alloc_size - 改进平均分配大小的计算
    if alloc_event.alloc_type == MALLOC or alloc_event.alloc_type == CALLOC: 
        if process.total_allocs > 0:
            process.avg_alloc_size = (process.avg_alloc_size * (process.total_allocs - 1) + alloc_event.size) / process.total_allocs
        else:
            process.avg_alloc_size = alloc_event.size
    elif alloc_event.alloc_type == REALLOC:
        if state.paired_alloc is not None:
            # 真正的 realloc，有之前的内存块
            size_diff = alloc_event.size - state.paired_alloc.size
            if process.total_allocs > 0:
                process.avg_alloc_size = (process.avg_alloc_size * (process.total_allocs - 1) + size_diff) / process.total_allocs
            else:
                process.avg_alloc_size = size_diff
        else:
            # realloc(NULL, size) - 等价于 malloc
            if process.total_allocs > 0:
                process.avg_alloc_size = (process.avg_alloc_size * (process.total_allocs - 1) + alloc_event.size) / process.total_allocs
            else:
                process.avg_alloc_size = alloc_event.size

    process.run_time = alloc_event.timestamp
    process.is_end = process_info.is_end

    mem_sum = 0
    for mem in mem_state:
        if mem.pid == pid:
            mem_sum += mem.size
    if mem_sum > process.max_size:
        process.max_size = mem_sum
    
    max_alloc_size = 0
    for mem in mem_state:
        if mem.pid == pid and mem.size > max_alloc_size:
            max_alloc_size = mem.size
    if max_alloc_size != 0:
        process.max_alloc_size = max_alloc_size

    # 计算recycle_ratio和leak_ratio
    total_alloc_size = 0
    total_free_size = 0
    
    for state in process.states:
        if state.alloc_event.alloc_type == FREE:
            if state.paired_alloc is not None:
                total_free_size += state.paired_alloc.size
        elif state.alloc_event.alloc_type == MALLOC or state.alloc_event.alloc_type == CALLOC:
            total_alloc_size += state.alloc_event.size
        else:   # realloc
            if state.paired_alloc is not None:
                # 真正的 realloc，只计算净增长
                size_diff = state.alloc_event.size - state.paired_alloc.size
                if size_diff > 0:
                    total_alloc_size += size_diff
                # realloc 中释放的部分不计入 total_free_size，因为它是内部操作
            else:
                # realloc(NULL, size) - 等价于 malloc
                total_alloc_size += state.alloc_event.size

    process.recycle_ratio = float(total_free_size / total_alloc_size) if total_alloc_size > 0 else 0.0
    process.leak_ratio = float(leak_bytes / total_alloc_size) if total_alloc_size > 0 and leak_bytes != -1 else -1.0    # if leak_bytes == -1, that means leak_ratio needs to be predicted

    # extract_features
    try:
        features = extract_features(process)
        process.features = features
        state.features = features
    except Exception as e:
        traceback.print_exc()
        return process

    # 注意：这里不需要再次添加到 processes，因为上面已经添加了
    return process

def save_feature(f, pid, features):
    features_unit_table = {
        "event_timestamp": "\n",
        "type": "\n",
        "addr": "\n",
        "size": "bytes\n",
        "alloc_free_latency": "ns\n",
        "total_alloc": "times\n",
        "frequency": "times/ms\n",
        "max_alloc_size": "bytes\n",
        "avg_alloc_size": "bytes\n",
        "alloc_free_ratio": "\n",
        "fragmentation": "\n",
        "max_mem_utilization": "bytes\n",
        "recycle_ratio": "\n",  # 现在作为普通特征
        "leak_ratio": "\n",     # LSAN提供的泄漏率标签
        "mem_usage_growth": "bytes/ms\n",
        "long_live_blocks": "\n",
        "mem_usage_std": "\n",
        "large_block_retention": "\n",
    }

    path = os.path.dirname(os.path.abspath(__file__)) + "/features/"
    filename = "features.txt"
    f.write(f"========================PID: {pid}========================\n")
    for key, value in features.items():
        unit = features_unit_table.get(key, "\n")
        f.write(f"{key}: {value} {unit}")
