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
    def __init__(self, alloc_event=None, **kwargs):
        if alloc_event is not None:
            # 原有的初始化方式
            self.pid = alloc_event.pid
            self.size = alloc_event.size
            self.addr = alloc_event.addr
            self.timestamp = alloc_event.timestamp
            self.alloc_type = alloc_event.alloc_type
            self.prev_ptr = alloc_event.prev_ptr  # for realloc, this is the previous pointer
        else:
            # 新的关键字参数初始化方式
            self.pid = kwargs.get('pid', 0)
            self.size = kwargs.get('size', 0)
            self.addr = kwargs.get('addr', 0)
            self.timestamp = kwargs.get('timestamp', 0)
            self.alloc_type = kwargs.get('alloc_type', MALLOC)
            self.prev_ptr = kwargs.get('prev_ptr', 0)
            self.lsan_check_id = kwargs.get('lsan_check_id', -1)  # LSAN检查ID
            
            # leak bytes 应当为“距离上一次检测新增的泄漏”
            self.raw_leak_bytes = kwargs.get('raw_leak_bytes', -1)
            self.leak_bytes = 0
            self.alloc_site = kwargs.get('alloc_site', None)  # 关联的AllocSite对象

        with alloc_events_list_lock:
            if self.pid not in alloc_events.keys():
                alloc_events[self.pid] = []
            alloc_events[self.pid].append(self)

    def find_paired_alloc(self):
        # if the alloc type == free or realloc, then get the previous alloc event.
        self.paired_alloc = None

        with alloc_events_list_lock:
            # 对于 FREE，寻找相同地址的分配事件
            for state in reversed(alloc_events[self.pid]):
                if self.alloc_type == FREE and (state.alloc_type != FREE and self.addr == state.addr):
                    self.paired_alloc = state
                    break
                    
                elif self.alloc_type == REALLOC and self.prev_ptr != 0 and (state.alloc_type != FREE and self.prev_ptr == state.addr):
                    self.paired_alloc = state
                    break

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
            # 基础即时指标
            'current_num_allocs': current_data.get('num_allocs', 0),
            'current_num_frees': current_data.get('num_frees', 0),
            'current_size_alloc': current_data.get('size_alloc', 0),
            'current_size_free': current_data.get('size_free', 0),
            'current_lifetime_free': current_data.get('lifetime_free', 0),
            
            # 衍生即时特征
            'current_alloc_free_ratio': current_data.get('num_allocs', 0) / max(current_data.get('num_frees', 1), 1),
            'current_size_ratio': current_data.get('size_alloc', 0) / max(current_data.get('size_free', 1), 1),
            'current_avg_alloc_size': current_data.get('size_alloc', 0) / max(current_data.get('num_allocs', 1), 1),
            'current_net_memory': current_data.get('size_alloc', 0) - current_data.get('size_free', 0),
            'current_net_objects': current_data.get('num_allocs', 0) - current_data.get('num_frees', 0),
            # 值得商榷的特征
            'current_avg_lifetime': current_data.get('lifetime_free', 0) / max(current_data.get('num_frees', 1), 1),
        }

    except Exception:
        logging.exception("Error in extract_instantaneous_features")
        return None
    
    return features

def extract_window_features(pid, current_epoch, window_size=5):
    try:
        """滑动窗口特征 - 最近5个epoch"""
        window_epochs = sorted([epoch for epoch in junior_features[pid].keys() if epoch <= current_epoch])[-window_size:]
        
        # 收集窗口内的数据
        window_allocs = []
        window_frees = []
        window_size_alloc = []
        window_size_free = []
        window_net_memory = []
        window_net_objects = []
        
        for epoch in window_epochs:
            epoch_data = junior_features[pid][epoch]
            
            window_allocs.append(epoch_data.get('num_allocs', 0))
            window_frees.append(epoch_data.get('num_frees', 0))
            window_size_alloc.append(epoch_data.get('size_alloc', 0))
            window_size_free.append(epoch_data.get('size_free', 0))
            window_net_memory.append(epoch_data.get('size_alloc', 0) - epoch_data.get('size_free', 0))
            window_net_objects.append(epoch_data.get('num_allocs', 0) - epoch_data.get('num_frees', 0))
        
        features = {
            # 趋势特征
            'alloc_trend_5epoch': calculate_trend(window_allocs),
            'free_trend_5epoch': calculate_trend(window_frees),
            'memory_trend_5epoch': calculate_trend(window_net_memory),
            'object_trend_5epoch': calculate_trend(window_net_objects),
            
            # 波动性特征
            'alloc_volatility_5epoch': np.std(window_allocs) if len(window_allocs) > 1 else 0,
            'memory_volatility_5epoch': np.std(window_net_memory) if len(window_net_memory) > 1 else 0,
            
            # 统计特征
            'avg_allocs_5epoch': np.mean(window_allocs),
            'max_allocs_5epoch': max(window_allocs),
            'avg_net_memory_5epoch': np.mean(window_net_memory),
            'max_net_memory_5epoch': max(window_net_memory),
            'total_allocs_5epoch': sum(window_allocs),
            'total_frees_5epoch': sum(window_frees),
            
            # 变化率特征
            'alloc_acceleration_5epoch': calculate_acceleration(window_allocs),
            'memory_acceleration_5epoch': calculate_acceleration(window_net_memory),
            
            # 窗口内平衡特征
            'window_alloc_free_ratio': sum(window_allocs) / max(sum(window_frees), 1),
            'window_size_ratio': sum(window_size_alloc) / max(sum(window_size_free), 1),
        }

        # 提取leak bytes
        features['leak_bytes'] = junior_features[pid][current_epoch]['leak_bytes']

    except Exception:
        logging.exception("Error in extract_window_features")
        return None
    
    return features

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

def calculate_acceleration(values):
    """计算加速度（二阶导数）"""
    if len(values) < 3:
        return 0
    try:
        # 计算一阶差分的趋势
        diff1 = np.diff(values)
        return calculate_trend(diff1)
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
def extract_final_features(pid, current_epoch):
    # 1. 即时特征 - 当前epoch
    instantaneous_features = extract_instantaneous_features(pid, current_epoch)
    
    # 2. 滑动窗口特征 - 最近5个epoch
    window_features = extract_window_features(pid, current_epoch)

    # 合并所有特征
    all_features = {
        **instantaneous_features,
        **window_features,
    }
    
    return all_features

# 主要负责将分配事件插入到组织结构中，并且计算出初级特征，使事件之间形成完整的时序结构
def extract_junior_features(alloc_event: AllocEvent):
    try:
        alloc_event.find_paired_alloc()  # 确保分配事件关联了配对的释放事件
        # 处理事件以创建/更新AllocSite
        pid = alloc_event.pid
        alloc_type = alloc_types[alloc_event.alloc_type]

        with junior_features_lock:
            # 确保进程存在（简化版本）
            if pid not in junior_features.keys():
                junior_features[pid] = {}
        with final_features_lock:
            # 确保进程存在（简化版本）
            if pid not in final_features.keys():
                final_features[pid] = {}
            
        # 计算当前epoch
        current_epoch = calculate_epoch(processes[pid], alloc_event.timestamp)
        current_process = junior_features[pid]
        
        # 确保epoch存在
        with junior_features_lock:
            if current_epoch not in current_process.keys():
                current_process[current_epoch] = {
                    "num_allocs": 0,
                    "num_frees": 0,
                    "size_alloc": 0,
                    "size_free": 0,
                    # ?
                    "lifetime_free": 0,
                    "leak_bytes": 0,
                }
        
            # 更新epoch数据
            if alloc_type != FREE:
                current_process[current_epoch]["num_allocs"] += 1
                current_process[current_epoch]["size_alloc"] += alloc_event.size
            else:
                current_process[current_epoch]["num_frees"] += 1
                current_process[current_epoch]["size_free"] += alloc_event.paired_alloc.size

            current_process[current_epoch]["leak_bytes"] += alloc_event.leak_bytes
            current_process[current_epoch]["lsan_check_id"] = alloc_event.lsan_check_id
        
    except Exception as e:
        logging.exception("Error in extract_junior_features")
        return None

def extract_features(pid, current_epoch):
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
        features = extract_final_features(pid, current_epoch)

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
        # 即时特征
        "current_num_allocs": "times\n",
        "current_num_frees": "times\n",
        "current_size_alloc": "bytes\n",
        "current_size_free": "bytes\n",
        "current_lifetime_free": "epochs\n",
        "current_alloc_free_ratio": "\n",
        "current_size_ratio": "\n",
        "current_avg_alloc_size": "bytes\n",
        "current_net_memory": "bytes\n",
        "current_net_objects": "objects\n",
        "current_avg_lifetime": "epochs\n",
        
        # 滑动窗口特征 (5 epoch)
        "alloc_trend_5epoch": "times/epoch\n",
        "free_trend_5epoch": "times/epoch\n",
        "memory_trend_5epoch": "bytes/epoch\n",
        "object_trend_5epoch": "objects/epoch\n",
        "alloc_volatility_5epoch": "times\n",
        "memory_volatility_5epoch": "bytes\n",
        "avg_allocs_5epoch": "times\n",
        "max_allocs_5epoch": "times\n",
        "avg_net_memory_5epoch": "bytes\n",
        "max_net_memory_5epoch": "bytes\n",
        "total_allocs_5epoch": "times\n",
        "total_frees_5epoch": "times\n",
        "alloc_acceleration_5epoch": "times/epoch²\n",
        "memory_acceleration_5epoch": "bytes/epoch²\n",
        "window_alloc_free_ratio": "\n",
        "window_size_ratio": "\n",
        
        # 全局特征
        "existingCountGlobalRatio": "\n",
        "existingSizeGlobalRatio": "\n",
        "epochCountGap": "\n",
        "epochCount_percentile": "\n",
        "relative_activity": "\n",
        "global_outlier_score": "\n",
        
        # 累积统计特征
        "cumulative_allocs": "times\n",
        "cumulative_frees": "times\n", 
        "cumulative_net_objects": "objects\n",
        "cumulative_net_size": "bytes\n",
        "active_epoch_count": "epochs\n",
        
        # 时序统计特征
        "alloc_trend": "times/epoch\n",
        "free_trend": "times/epoch\n",
        "memory_trend": "bytes/epoch\n",
        "size_trend": "bytes/epoch\n",
        "alloc_mean": "times\n",
        "alloc_std": "times\n",
        "alloc_max": "times\n",
        "memory_mean": "bytes\n",
        "memory_std": "bytes\n",
        "memory_max": "bytes\n",
        "window_length": "epochs\n",
        "window_start_epoch": "epoch\n",
        "window_end_epoch": "epoch\n",
    }

    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "features", "features.txt")
    with open(path, "w") as f:
        for pid, epochs in final_features.items():
            f.write(f"========================PID: {pid}========================\n")
            for epoch, features in epochs.items():
                f.write(f"--- Epoch: {epoch} ---\n")
                for key, value in features.items():
                    unit = features_unit_table.get(key, "\n")
                    f.write(f"{key}: {value} {unit}")
