import datetime
import time
import numpy as np
import os
import ctypes
from config import *

"""
Machine Learning Memory Analyzer

analyze memory problem based on machine learning.
"""

processes = {}
all_features = {}

class State:
    def __init__(self, alloc_event, mem_state):
        self.pid = alloc_event.pid
        self.alloc_event = alloc_event
        self.mem_in_use = mem_state.copy()
        self.features = None

        # find previous alloc event(excluding free())
        self.prev_alloc = None
        for state in reversed(processes[self.pid].states):
            if state.alloc_event.alloc_type != FREE and alloc_event.alloc_type != FREE:
                self.prev_alloc = state.alloc_event

        # if the alloc type == free, then get the previous alloc event.
        self.paired_alloc = None
        for state in reversed(processes[self.pid].states):
            if state.alloc_event.alloc_type != FREE and alloc_event.alloc_type == FREE and alloc_event.addr == state.alloc_event.addr:
                self.paired_alloc = state.alloc_event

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
        self.states = []
        self.run_time = 0
        self.is_end = 0
        self.features = None

# extract features of the current state
def extract_features(process: Process):
    features = {}

    state: State = process.states[-1]
    alloc_event = state.alloc_event
    mem_in_use = state.mem_in_use
    current_process: Process = processes[alloc_event.pid]

    features["total_alloc"] = current_process.total_allocs
    features["frequency"] = float(current_process.total_allocs / ((time.time_ns() - current_process.start_timestamp) / 1000_000)) # milli sec accuracy 
    features["max_alloc_size"] = current_process.max_alloc_size
    features["avg_alloc_size"] = current_process.avg_alloc_size
    features["alloc_free_ratio"] = float(current_process.total_frees / current_process.total_allocs)
    if current_process.max_alloc_size != 0:
        features["fragmentation"] = 1.0 - float(current_process.max_size / current_process.max_alloc_size)
    features["max_mem_utilization"] = float(current_process.max_size / (os.sysconf('SC_PAGE_SIZE') * os.sysconf('SC_PHYS_PAGES')))
    features["recycle_ratio"] = current_process.recycle_ratio
    features["end_leak_ratio"] = float(sum([mem.size for mem in current_process.states[-1].mem_in_use]) / current_process.max_size)

    latest_alloc = state.alloc_event
    latest_alloc_prev = state.prev_alloc
    if latest_alloc_prev != None:
        features["mem_usage_growth"] = float((latest_alloc.size - latest_alloc_prev.size) / ((latest_alloc.timestamp - latest_alloc_prev.timestamp) / 1000_000))

    # long live blocks
    features["long_live_blocks"] = []
    for mem in state.mem_in_use:
        if float(time.time_ns() - mem.timestamp) > float(time.time_ns() - current_process.start_timestamp) * 0.7:
            features["long_live_blocks"].append(mem)

    # mem size std
    mem_size_data = np.array([mem.size for mem in mem_in_use])
    features["mem_usage_std"] = np.std(mem_size_data)

    if alloc_event.alloc_type == FREE:
        features["alloc_free_latency"] = alloc_event.timestamp - state.paired_alloc.timestamp

    # free_leak_ratio
    expected_free_times = 0
    actual_free_times = 0
    for state in current_process.states:
        if state.alloc_event.alloc_type == MALLOC or state.alloc_event.alloc_type == CALLOC:
            expected_free_times += 1
        elif state.alloc_event.alloc_type == FREE:
            actual_free_times += 1

    features["free_leak_ratio"] = float(actual_free_times / expected_free_times)

    # large_block_retention
    large_block_count = 0
    for state in current_process.states:
        if state.alloc_event.size >= LARGE_BLOCK_THRESHOLD:
            large_block_count += 1

    features["large_block_retention"] = float(len(features["long_live_blocks"]) / large_block_count)

    return features

# initialize or update the process data
def data_preprocessing(alloc_event, mem_state, target_processes):
    pid = alloc_event.pid
    pid_ctype = ctypes.c_ulonglong(pid)
    process_info = target_processes[pid_ctype]

    if pid not in processes.keys():
        processes[pid] = Process(pid)

    process = processes[pid]
    process.total_allocs = process_info.total_allocs
    process.max_size = process_info.max_size
    process.start_timestamp = process_info.start_timestamp
    process.avg_alloc_size = (process.avg_alloc_size + alloc_event.size) / process.total_allocs
    process.runtime = time.time_ns() - process.start_timestamp
    process.is_end = process_info.is_end

    max_alloc_size = 0
    for mem in mem_state:
        if mem.pid == pid and mem.size > max_alloc_size:
            max_alloc_size = mem.size
    if max_alloc_size == 0:
        process.max_alloc_size = max_alloc_size

    total_alloc_size = 0
    total_free_size = 0
    for state in process.states:
        if state.alloc_event.alloc_type == FREE:
            total_free_size += state.alloc_event.size
        
        else:
            total_alloc_size += state.alloc_event.size
    if total_alloc_size != 0:
        process.recycle_ratio = float(total_free_size / total_alloc_size)
    
    process.states.append(State(alloc_event, mem_state))

    #extract_features
    process.features = extract_features(process)

    return process

def save_feature(f, pid, features):
    path = os.path.dirname(os.path.abspath(__file__)) + "/features/"
    filename = "features.txt"
    f.write(f"\n========================PID: {pid}========================\n")
    for key, value in features.items():
        f.write(f"{key}: {value}\n")