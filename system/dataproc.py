import time
import numpy as np
import os
import threading
from config import *

"""
Machine Learning Memory Analyzer

analyze memory problem based on machine learning.
"""

# 存储每个进程的LSAN结果
lsan_results = {}  # timestamp as key, LSANResult as value
alloc_events = {}  # pid as key, list of alloc events in a process as value
alloc_sites = {}    # pid as key, list of alloc_sites in a process as value 
final_features = {}  # pid as key, list of alloc sites in a process as value, then the alloc site as key, and the features as value
processes = {} # pid as key, start_timestamp as value

# lock for alloc_events list
alloc_events_list_lock = threading.Lock()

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
            self.leak_bytes = kwargs.get('leak_bytes', 0)
            self.alloc_site = kwargs.get('alloc_site', None)  # 关联的AllocSite对象

        with alloc_events_list_lock:
            if self.pid not in alloc_events.keys():
                alloc_events[self.pid] = []
            alloc_events[self.pid].append(self)

    def find_paired_alloc(self):
        # if the alloc type == free or realloc, then get the previous alloc event.
        self.paired_alloc = None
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

def extract_instantaneous_features(alloc_site: AllocSite, current_epoch):
    """即时特征 - 仅依赖当前epoch数据"""
    current_data = alloc_site.epochs.get(current_epoch, {
        "num_allocs": 0,
        "num_frees": 0,
        "size_alloc": 0,
        "size_free": 0,
        "lifetime_free": 0
    })
    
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
    
    return features

def extract_window_features(alloc_site: AllocSite, current_epoch, window_size=5):
    """滑动窗口特征 - 最近5个epoch"""
    window_start = max(0, current_epoch - window_size + 1)
    
    # 收集窗口内的数据
    window_allocs = []
    window_frees = []
    window_size_alloc = []
    window_size_free = []
    window_net_memory = []
    window_net_objects = []
    
    for epoch in range(window_start, current_epoch + 1):
        epoch_data = alloc_site.epochs.get(epoch, {
            "num_allocs": 0,
            "num_frees": 0,
            "size_alloc": 0,
            "size_free": 0,
            "lifetime_free": 0
        })
        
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
    
    return features

def extract_global_features(alloc_site: AllocSite, current_epoch):
    """全局特征 - 与同进程其他allocation sites对比"""
    pid = alloc_site.pid
    all_sites = alloc_sites.get(pid, {})
    
    if len(all_sites) <= 1:
        # 如果只有一个site，返回默认值
        return {
            'existingCountGlobalRatio': 1.0,
            'existingSizeGlobalRatio': 1.0,
            'epochCountGap': 1.0,
            'epochCount_percentile': 1.0,
            'relative_activity': 1.0,
            'global_outlier_score': 0.0
        }
    
    # 计算当前site的指标
    current_total_allocs = sum(e.get('num_allocs', 0) for e in alloc_site.epochs.values())
    current_total_frees = sum(e.get('num_frees', 0) for e in alloc_site.epochs.values())
    current_total_alloc_size = sum(e.get('size_alloc', 0) for e in alloc_site.epochs.values())
    current_total_free_size = sum(e.get('size_free', 0) for e in alloc_site.epochs.values())
    
    current_existing_objects = max(0, current_total_allocs - current_total_frees)
    current_existing_size = max(0, current_total_alloc_size - current_total_free_size)
    current_epoch_count = len([e for e in alloc_site.epochs.keys() if has_live_objects(alloc_site, e)])
    
    # 计算全局统计
    all_existing_objects = 0
    all_existing_size = 0
    all_epoch_counts = []
    
    for site in all_sites.values():
        site_allocs = sum(e.get('num_allocs', 0) for e in site.epochs.values())
        site_frees = sum(e.get('num_frees', 0) for e in site.epochs.values())
        site_alloc_size = sum(e.get('size_alloc', 0) for e in site.epochs.values())
        site_free_size = sum(e.get('size_free', 0) for e in site.epochs.values())
        
        all_existing_objects += max(0, site_allocs - site_frees)
        all_existing_size += max(0, site_alloc_size - site_free_size)
        
        site_epoch_count = len([e for e in site.epochs.keys() if has_live_objects(site, e)])
        all_epoch_counts.append(site_epoch_count)
    
    features = {
        # 论文中的全局特征
        'existingCountGlobalRatio': current_existing_objects / max(all_existing_objects, 1),
        'existingSizeGlobalRatio': current_existing_size / max(all_existing_size, 1),
        'epochCountGap': calculate_epoch_count_gap(current_epoch_count, all_epoch_counts),
        
        # 扩展的全局特征
        'epochCount_percentile': calculate_percentile(current_epoch_count, all_epoch_counts),
        'relative_activity': current_existing_objects / max(np.mean(all_epoch_counts), 1),
        'global_outlier_score': calculate_outlier_score(current_epoch_count, all_epoch_counts),
    }
    
    return features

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

def has_live_objects(alloc_site, epoch):
    """检查某个epoch是否有live objects"""
    cumulative_allocs = 0
    cumulative_frees = 0
    
    for e in range(0, epoch + 1):
        if e in alloc_site.epochs:
            cumulative_allocs += alloc_site.epochs[e].get('num_allocs', 0)
            cumulative_frees += alloc_site.epochs[e].get('num_frees', 0)
    
    return cumulative_allocs > cumulative_frees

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
def extract_final_features(alloc_site: AllocSite, current_epoch):
    """提取特征：即时 + 滑动窗口 + 全局"""
    if not alloc_site.epochs:
        return {}
    
    # 1. 即时特征 - 当前epoch
    instantaneous_features = extract_instantaneous_features(alloc_site, current_epoch)
    
    # 2. 滑动窗口特征 - 最近5个epoch
    window_features = extract_window_features(alloc_site, current_epoch, window_size=5)
    
    # 3. 全局特征 - 与同进程其他allocation sites对比
    global_features = extract_global_features(alloc_site, current_epoch)
    
    # 合并所有特征
    all_features = {
        **instantaneous_features,
        **window_features,
        **global_features
    }
    
    return all_features

def extract_features(alloc_event: AllocEvent):
    """
    处理分配事件并提取特征的简化接口
    
    Args:
        alloc_event: AllocEvent对象
        mem_state: 内存状态列表（用于兼容性，但在时序架构中不直接使用）
        
    Returns:
        dict: 提取的特征字典，如果无法提取则返回None
    """
    try:
        alloc_event.find_paired_alloc()  # 确保分配事件关联了配对的释放事件
        # 处理事件以创建/更新AllocSite
        pid = alloc_event.pid
        site = alloc_event.alloc_site
        alloc_type = alloc_types[alloc_event.alloc_type]
        
        # 确保进程存在（简化版本）
        if pid not in final_features:
            final_features[pid] = {}
        
        # 确保站点存在
        if site not in final_features[pid]:
            final_features[pid][site] = {}
            
        if pid not in alloc_sites:
            alloc_sites[pid] = {}
            
        if site not in alloc_sites[pid]:
            alloc_sites[pid][site] = AllocSite(site, alloc_type, pid, alloc_event.timestamp)
        
        current_alloc_site = alloc_sites[pid][site]
        
        # 计算当前epoch
        current_epoch = calculate_epoch(alloc_event.timestamp, alloc_event.timestamp)
        
        # 确保epoch存在
        if current_epoch not in current_alloc_site.epochs:
            current_alloc_site.epochs[current_epoch] = {
                "num_allocs": 0,
                "num_frees": 0,
                "size_alloc": 0,
                "size_free": 0,
                "lifetime_free": 0,
            }
        
        # 更新epoch数据
        if alloc_type != FREE:
            current_alloc_site.epochs[current_epoch]["num_allocs"] += 1
            current_alloc_site.epochs[current_epoch]["size_alloc"] += alloc_event.size
        else:
            current_alloc_site.epochs[current_epoch]["num_frees"] += 1
            current_alloc_site.epochs[current_epoch]["size_free"] += alloc_event.paired_alloc.size
        
        # 提取特征
        features = extract_final_features(current_alloc_site, current_epoch)

        # 插入leak bytes作为标签
        features['leak_bytes'] = alloc_event.leak_bytes if alloc_event.leak_bytes >= 0 else 0
        
        # 存储到final_features结构中
        if features:
            final_features[pid][site][current_epoch] = features
        
        return features
        
    except Exception as e:
        print(f"Error in process_alloc_event_and_extract_features: {e}")
        return None

def calculate_epoch(start, end):
    return int((end - start) / EPOCH)

def save_feature():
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
        for pid, sites in final_features.items():
            f.write(f"========================PID: {pid}========================\n")
            for site, epochs in sites.items():
                f.write(f"--------- Site: {site} ---------\n")
                for epochs, features in epochs.items():
                    f.write(f"--- Epoch: {epochs} ---\n")
                    for key, value in features.items():
                        unit = features_unit_table.get(key, "\n")
                        f.write(f"{key}: {value} {unit}")
