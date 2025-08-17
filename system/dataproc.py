import time
import numpy as np
import os
import logging
import threading
import traceback
from config import *

"""
Machine Learning Memory Analyzer

analyze memory problem based on machine learning.
"""

# 存储每个进程的LSAN结果
lsan_results = {}           # timestamp as key, LSANResult as value
alloc_events = {}           # pid -> list of alloc events
junior_features = {}        # pid -> epoch -> features dict
final_features = {}         # pid -> epoch -> features dict
processes = {}              # pid as key, start_timestamp as value

# lock for alloc_events list
alloc_events_list_lock = threading.Lock()
# lock for final_features
final_features_lock = threading.Lock()
# lock for alloc_sites
junior_features_lock = threading.Lock()
# lock for processes
processes_lock = threading.Lock()

class AllocSite(object):
    def __init__(self, addr, alloc_type, pid, start_timestamp):
        # alloc site's fix attributes
        self.addr = addr
        self.alloc_type = alloc_type
        self.pid = pid
        self.start_timestamp = start_timestamp
        # epoch features dict
        self.epochs = {}

    def __repr__(self):
        return f"AllocSite(addr={self.addr}, alloc_type={self.alloc_type}, pid={self.pid}, alloc_count={self.alloc_count}, free_count={self.free_count}, alloc_size={self.alloc_size}, free_size={self.free_size})"

class AllocEvent:
    def __init__(self, **kwargs):
        # 新的关键字参数初始化方式
        self.pid = kwargs.get('pid', 0)
        self.size = kwargs.get('size', 0)
        self.addr = kwargs.get('addr', 0)
        self.timestamp = kwargs.get('timestamp', 0)
        self.alloc_type = kwargs.get('alloc_type', MALLOC)
        self.prev_ptr = kwargs.get('prev_ptr', 0)
        self.prev_timestamp = kwargs.get('prev_timestamp', 0)  # paired alloc's timestamp

    def __repr__(self):
        return f"AllocEvent(pid={self.pid}, size={self.size}, addr={self.addr}, timestamp={self.timestamp}, alloc_type={self.alloc_type}, prev_ptr={self.prev_ptr}, is_alloc={self.is_alloc}, call_stack={self.call_stack})"
    
def setup_logging(log_dir):
    """
    设置日志记录
    
    Args:
        log_dir: 日志文件目录
    """
    # 确保日志目录存在
    os.makedirs(log_dir, exist_ok=True)
    
    # 使用固定的日志文件名
    log_filename = os.path.join(log_dir, 'model_training.log')
    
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

def extract_instantaneous_features(pid, current_epoch):
    """即时特征 - 仅依赖当前epoch数据"""
    try:
        current_data = junior_features[pid][current_epoch]
        
        features = {
            # 衍生即时特征
            'current_alloc_free_ratio': current_data.get('num_allocs', 0) / max(current_data.get('num_frees', 1), 1),
            'current_size_ratio': current_data.get('size_alloc', 0) / max(current_data.get('size_free', 1), 1),
        }

    except Exception:
        logging.exception("Error in extract_instantaneous_features")
        return None
    
    return features

has_print_window_size = False
def extract_window_features(pid, current_epoch, window_size=WINDOW_SIZE):
    global has_print_window_size
    if not has_print_window_size:
        logging.info(f"Extracting window features with window size: {window_size}")
        has_print_window_size = True

    try:
        # record the current window size
        BEST_PARAMETERS['window_size'] = window_size
        """滑动窗口特征 - 最近window_size个epoch"""
        all_epochs = sorted([epoch for epoch in junior_features[pid].keys() if epoch <= current_epoch])
        if len(all_epochs) < window_size:
            window_epochs = all_epochs
        else:
            window_epochs = all_epochs[-window_size:]
        
        # 收集窗口内的数据
        window_allocs = []
        window_frees = []
        window_size_alloc = []
        window_size_free = []
        window_net_memory = []
        window_net_objects = []
        window_lifetime_free = []
        positive_net_mem_epochs = 0
        zero_alloc_epochs = 0
        
        for epoch in window_epochs:
            epoch_data = junior_features[pid][epoch]
            net_memory = epoch_data.get('size_alloc', 0) - epoch_data.get('size_free', 0)
            
            window_allocs.append(epoch_data.get('num_allocs', 0))
            window_frees.append(epoch_data.get('num_frees', 0))
            window_size_alloc.append(epoch_data.get('size_alloc', 0))
            window_size_free.append(epoch_data.get('size_free', 0))
            window_net_memory.append(net_memory)
            window_net_objects.append(epoch_data.get('num_allocs', 0) - epoch_data.get('num_frees', 0))
            window_lifetime_free.append(epoch_data.get('lifetime_free', 0))

            if net_memory > 0:
                positive_net_mem_epochs += 1
            elif net_memory == 0:
                zero_alloc_epochs += 1
        
        features = {
            # 趋势特征
            'alloc_trend_in_window': calculate_trend(window_allocs),
            'free_trend_in_window': calculate_trend(window_frees),
            'memory_trend_in_window': calculate_trend(window_net_memory),
            'object_trend_in_window': calculate_trend(window_net_objects),
            
            # 波动性特征
            'alloc_volatility_in_window': np.std(window_allocs) if len(window_allocs) > 1 else 0,
            'memory_volatility_in_window': np.std(window_net_memory) if len(window_net_memory) > 1 else 0,
            
            # 窗口内平衡特征
            'window_alloc_free_ratio': sum(window_allocs) / max(sum(window_frees), 1),
            'window_size_ratio': sum(window_size_alloc) / max(sum(window_size_free), 1),
            
            # net memory相关特征
            'positive_net_mem_epochs_ratio_in_window': positive_net_mem_epochs / max(len(window_epochs), 1) if len(window_epochs) > 0 else 0,
            'zero_alloc_epochs_ratio_in_window': zero_alloc_epochs / max(len(window_epochs), 1) if len(window_epochs) > 0 else 0,

            # lifetime_free ratio
            'lifetime_free_ratio_in_window': sum(window_lifetime_free) / max(len(window_epochs), 1),

            # Peak and Extremity Features
            'peak_to_avg_net_memory_ratio_in_window': (max(window_net_memory) / max(np.mean(window_net_memory), 1)) if np.mean(window_net_memory) > 0 else 0,
            'peak_to_ave_allocs_ratio_in_window': (max(window_allocs) / max(np.mean(window_allocs), 1)) if np.mean(window_allocs) > 0 else 0,
            'peak_to_ave_lifetime_free_ratio_in_window': (max(window_lifetime_free) / max(np.mean(window_lifetime_free), 1)) if np.mean(window_lifetime_free) > 0 else 0,
        }

        if 'leak_bytes' in junior_features[pid][current_epoch].keys():
            # 提取leak bytes
            features['leak_bytes'] = junior_features[pid][current_epoch]['leak_bytes']

    except Exception:
        logging.exception("Error in extract_window_features")
        return None
    
    return features

def extract_final_features_run_time(pid):
    try:
        # the final epoch is the current epoch
        current_process = junior_features[pid]
        if len(current_process.keys()) == 0:
            return None
        current_epoch = sorted(current_process.keys())[-1]

        instantaneous_features = extract_instantaneous_features(pid, current_epoch)
        window_features = extract_window_features(pid, current_epoch)
        all_features = {
            **instantaneous_features,
            **window_features,
        }

    except Exception as e:
        logging.exception("Error in extract_final_features_run_time")
        return None

    return all_features 

def extract_features_run_time(pid):
    try:
        return extract_final_features_run_time(pid)

    except Exception as e:
        logging.exception("Error in extract_features_run_time")
        return None

# 全局特征提取，时间复杂度优化版本 - 单次遍历更新所有epoch的全局特征
def extract_global_features(pid):
    """全局特征 - 迭代所有epoch，为每个epoch计算累积的全局特征"""
    try:
        current_process = junior_features[pid]

        # 获取所有epoch并按时间顺序排序
        epochs = sorted(current_process.keys())
        
        # 初始化累积变量
        cumulative_allocs = 0
        cumulative_frees = 0
        cumulative_alloc_size = 0
        cumulative_free_size = 0
        
        for epoch in epochs:
            epoch_data = current_process[epoch]
            
            # 更新累积值
            cumulative_allocs += epoch_data.get('num_allocs', 0)
            cumulative_frees += epoch_data.get('num_frees', 0)
            cumulative_alloc_size += epoch_data.get('size_alloc', 0)
            cumulative_free_size += epoch_data.get('size_free', 0)
            
            # 计算当前时刻的存活对象和大小
            current_existing_objects = max(0, cumulative_allocs - cumulative_frees)
            current_existing_size = max(0, cumulative_alloc_size - cumulative_free_size)
            
            # 计算全局特征
            with final_features_lock:
                # 论文中的全局特征
                final_features[pid][epoch]['existingCountGlobalRatio'] = current_existing_objects / max(cumulative_allocs, 1)
                final_features[pid][epoch]['existingSizeGlobalRatio'] = current_existing_size / max(cumulative_alloc_size, 1)
        
    except Exception:
        logging.exception("Error in extract_global_features")
        return None

def calculate_trend(values):
    """计算线性趋势斜率"""
    if len(values) < 2:
        return 0
    x = np.arange(len(values))
    try:
        slope = np.polyfit(x, values, 1)[0]
        return slope
    except:
        return 0

def calculate_epoch_count_gap(current_count, all_counts):
    """计算epochCountGap"""
    if not all_counts or len(all_counts) <= 1:
        return 1.0
    
    lower_counts = [c for c in all_counts if c < current_count]
    if not lower_counts:
        return 1.0
    
    highest_lower = max(lower_counts)
    return current_count / max(highest_lower, 1)

def calculate_percentile(value, all_values):
    """计算value在all_values中的百分位"""
    if not all_values:
        return 1.0
    
    all_values_sorted = sorted(all_values)
    rank = sum(1 for v in all_values_sorted if v <= value)
    return rank / len(all_values_sorted)

def calculate_outlier_score(value, all_values):
    """计算异常值得分（基于z-score）"""
    if len(all_values) < 2:
        return 0.0
    
    mean_val = np.mean(all_values)
    std_val = np.std(all_values)
    
    if std_val == 0:
        return 0.0
    
    z_score = abs(value - mean_val) / std_val
    return min(z_score / 3.0, 1.0)  # 归一化到[0,1]

# extract features of the current state
def extract_final_features(pid, current_epoch, window_size=WINDOW_SIZE):
    # 1. 即时特征 - 当前epoch
    instantaneous_features = extract_instantaneous_features(pid, current_epoch)
    
    # 2. 滑动窗口特征 - 最近5个epoch
    window_features = extract_window_features(pid, current_epoch, window_size)

    # 合并所有特征
    all_features = {
        **instantaneous_features,
        **window_features,
    }
    
    return all_features

# 主要负责将分配事件插入到组织结构中，并且计算出初级特征，使事件之间形成完整的时序结构
def extract_junior_features(alloc_event: AllocEvent):
    try:
        # 处理事件以创建/更新AllocSite
        pid = alloc_event.pid
        alloc_type = alloc_event.alloc_type

        with junior_features_lock:
            # 确保进程存在（简化版本）
            if pid not in junior_features.keys():
                junior_features[pid] = {}
        with final_features_lock:
            # 确保进程存在（简化版本）
            if pid not in final_features.keys():
                final_features[pid] = {}
            
        # 计算当前epoch
        current_epoch = calculate_epoch(processes[pid]['start_timestamp'], alloc_event.timestamp)
        current_process = junior_features[pid]
        
        # 确保epoch存在
        with junior_features_lock:
            if current_epoch not in current_process.keys():
                current_process[current_epoch] = {
                    "num_allocs": 0,
                    "num_frees": 0,
                    "size_alloc": 0,
                    "size_free": 0,
                    "lifetime_free": 0,
                }
        
            # 更新epoch数据
            if alloc_type != FREE:
                current_process[current_epoch]["num_allocs"] += 1
                current_process[current_epoch]["size_alloc"] += alloc_event.size

            else:
                current_process[current_epoch]["num_frees"] += 1
                current_process[current_epoch]["size_free"] += alloc_event.size

            # 计算lifetime_free
            if (alloc_type == REALLOC or alloc_type == FREE) and alloc_event.prev_timestamp > 0:
                epoch_duration = calculate_epoch(alloc_event.prev_timestamp, alloc_event.timestamp)
                current_process[current_epoch]["lifetime_free"] += epoch_duration
        
    except Exception as e:
        logging.exception("Error in extract_junior_features")
        return None

def extract_junior_features_run_time(process_alloc_events: list, window_size=WINDOW_SIZE):
    try:
        # caution: don't slice the list, use the whole list, cause num of alloc_event != num of epochs
        for alloc_event in process_alloc_events:
            # 处理事件以创建/更新AllocSite
            pid = alloc_event.pid
            alloc_type = alloc_event.alloc_type

            # 计算当前epoch
            with processes_lock:
                current_epoch = calculate_epoch(processes[pid]['start_timestamp'], alloc_event.timestamp)
            current_process = junior_features[pid]
            
            # 确保epoch存在
            if current_epoch not in current_process.keys():
                current_process[current_epoch] = {
                    "num_allocs": 0,
                    "num_frees": 0,
                    "size_alloc": 0,
                    "size_free": 0,
                    "lifetime_free": 0,
                }
        
            # 更新epoch数据
            if alloc_type != FREE:
                current_process[current_epoch]["num_allocs"] += 1
                current_process[current_epoch]["size_alloc"] += alloc_event.size

            else:
                current_process[current_epoch]["num_frees"] += 1
                current_process[current_epoch]["size_free"] += alloc_event.size

            # 计算lifetime_free
            if (alloc_type == REALLOC or alloc_type == FREE) and alloc_event.prev_timestamp > 0:
                epoch_duration = calculate_epoch(alloc_event.prev_timestamp, alloc_event.timestamp)
                current_process[current_epoch]["lifetime_free"] += epoch_duration
        
    except Exception as e:
        logging.exception("Error in extract_junior_features")
        return None

def extract_features(pid, current_epoch, window_size=WINDOW_SIZE):
    """
    处理分配事件并提取特征的简化接口
    
    Args:
        alloc_event: AllocEvent对象
        mem_state: 内存状态列表（用于兼容性，但在时序架构中不直接使用）
        
    Returns:
        dict: 提取的特征字典，如果无法提取则返回None
    """
    try:
        # 提取特征
        features = extract_final_features(pid, current_epoch, window_size)

        # 存储到final_features结构中
        with final_features_lock:
            if features:
                final_features[pid][current_epoch] = features
        
        return features
        
    except Exception as e:
        logging.exception("Error in extract_features")
        return None

def calculate_epoch(start, end):
    return int((end - start) / EPOCH)

def save_features():
    features_unit_table = {
        # Instantaneous Features
        "current_num_allocs": "times",
        "current_num_frees": "times",
        "current_size_alloc": "bytes",
        "current_size_free": "bytes",
        "current_lifetime_free": "epochs",
        "current_alloc_free_ratio": "",
        "current_size_ratio": "",
        "current_avg_alloc_size": "bytes",
        "current_net_memory": "bytes",
        "current_net_objects": "objects",
        "current_avg_lifetime": "epochs",
        
        # Window Features
        "alloc_trend_in_window": "times/epoch",
        "free_trend_in_window": "times/epoch",
        "memory_trend_in_window": "bytes/epoch",
        "object_trend_in_window": "objects/epoch",
        "alloc_volatility_in_window": "times",
        "memory_volatility_in_window": "bytes",
        "avg_allocs_in_window": "times",
        "max_allocs_in_window": "times",
        "avg_net_memory_in_window": "bytes",
        "max_net_memory_in_window": "bytes",
        "total_allocs_in_window": "times",
        "total_frees_in_window": "times",
        "window_alloc_free_ratio": "",
        "window_size_ratio": "",
        
        # Global & Cumulative Features
        "existingCountGlobalRatio": "",
        "existingSizeGlobalRatio": "",
        "epochCountGap": "",
        "epochCount_percentile": "",
        "relative_activity": "",
        "global_outlier_score": "",
        "cumulative_allocs": "times",
        "cumulative_frees": "times",
        "cumulative_net_objects": "objects",
        "cumulative_net_size": "bytes",
        "active_epoch_count": "epochs",
        
        # Label
        "leak_bytes": "bytes",
    }

    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "features", "features.txt")
    with open(path, "w") as f:
        for pid, epochs in final_features.items():
            f.write(f"========================PID: {pid}========================\n")
            for epoch, features in epochs.items():
                f.write(f"--- Epoch: {epoch} ---\n")
                for key, value in features.items():
                    unit = features_unit_table.get(key, "")
                    if unit:
                        f.write(f"{key}: {value} {unit}\n")
                    else:
                        f.write(f"{key}: {value}\n")
