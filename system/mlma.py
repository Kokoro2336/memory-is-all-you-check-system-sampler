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

# 存储每个进程的LSAN结果
lsan_results = {}  # timestamp as key, LSANResult as value
alloc_events = {}  # pid as key, list of alloc events in a process as value
alloc_sites = {}    # pid as key, list of alloc_sites in a process as value 
final_features = {}  # pid as key, list of alloc sites in a process as value, then the alloc site as key, and the features as value

# 存储LSAN检测时间点，用于构建监督学习样本
lsan_detection_timestamps = {}  # pid as key, list of (timestamp, leak_bytes) as value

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
            
            # 新增时序分析相关字段
            self.is_alloc = kwargs.get('is_alloc', True)
            self.call_stack = kwargs.get('call_stack', '')
            self.leak_bytes = kwargs.get('leak_bytes', 0)

        if self.pid not in alloc_events.keys():
            alloc_events[self.pid] = []
        alloc_events[self.pid].append(self)
        alloc_events[self.pid].sort(key=lambda x: x.timestamp)

        # find previous alloc event(excluding free())
        self.prev_alloc = None
        for event in reversed(alloc_events[self.pid]):
            if event.timestamp < self.timestamp and event.alloc_type != FREE:
                self.prev_alloc = event
                break

        # if the alloc type == free or realloc, then get the previous alloc event.
        self.paired_alloc = None
        if self.alloc_type == FREE:
            # 对于 FREE，寻找相同地址的分配事件
            for state in reversed(alloc_events[self.pid]):
                if (state.alloc_type != FREE and self.addr == state.addr):
                    self.paired_alloc = state
                    break
                    
        elif self.alloc_type == REALLOC:
            # 对于 REALLOC，只有当 prev_ptr 不为 NULL 时才寻找配对
            if self.prev_ptr != 0:  # 检查是否为 NULL
                for state in reversed(alloc_events[self.pid]):
                    if (state.alloc_type != FREE and self.prev_ptr == state.addr):
                        self.paired_alloc = state
                        break
            # 如果 prev_ptr 为 NULL，paired_alloc 保持为 None，表示这是 realloc(NULL, size)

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
        return float('inf') if current_count > 0 else 1.0
    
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

def get_temporal_feature_sequence(pid, alloc_site_addr, start_epoch=None, end_epoch=None):
    """获取某个allocation site的时序特征序列"""
    if pid not in final_features or alloc_site_addr not in final_features[pid]:
        return []
    
    site_features = final_features[pid][alloc_site_addr]
    epochs = sorted(site_features.keys())
    
    if start_epoch is not None:
        epochs = [e for e in epochs if e >= start_epoch]
    if end_epoch is not None:
        epochs = [e for e in epochs if e <= end_epoch]
    
    temporal_sequence = []
    for epoch in epochs:
        feature_vector = site_features[epoch]
        temporal_sequence.append({
            'epoch': epoch,
            'features': feature_vector,
            'timestamp': epoch  # 可以根据需要转换为实际时间戳
        })
    
    return temporal_sequence

def prepare_temporal_training_data(window_size=10, prediction_horizon=1):
    """准备时序分析的训练数据
    
    Args:
        window_size: 用于预测的历史窗口大小
        prediction_horizon: 预测未来多少个epoch
    
    Returns:
        training_samples: 每个样本包含历史特征序列和未来标签
    """
    training_samples = []
    
    for pid in final_features:
        for alloc_site_addr in final_features[pid]:
            site_features = final_features[pid][alloc_site_addr]
            epochs = sorted(site_features.keys())
            
            # 为每个allocation site创建时序样本
            for i in range(window_size, len(epochs) - prediction_horizon + 1):
                # 历史特征窗口
                history_epochs = epochs[i-window_size:i]
                history_features = []
                
                for epoch in history_epochs:
                    history_features.append(site_features[epoch])
                
                # 未来标签（可以是泄漏概率、内存增长等）
                future_epoch = epochs[i + prediction_horizon - 1]
                future_features = site_features[future_epoch]
                
                # 计算标签（例如：未来是否有内存泄漏趋势）
                label = calculate_leak_label(history_features, future_features)
                
                sample = {
                    'pid': pid,
                    'alloc_site': alloc_site_addr,
                    'history_window': history_features,
                    'current_epoch': epochs[i-1],
                    'prediction_epoch': future_epoch,
                    'label': label,
                    'metadata': {
                        'window_size': window_size,
                        'prediction_horizon': prediction_horizon
                    }
                }
                
                training_samples.append(sample)
    
    return training_samples

def calculate_leak_label(history_features, future_features):
    """根据历史和未来特征计算泄漏标签"""
    # 简单的启发式规则，可以根据需要修改
    
    # 检查内存增长趋势
    memory_trends = [f.get('memory_trend_5epoch', 0) for f in history_features[-3:]]
    avg_memory_trend = np.mean(memory_trends) if memory_trends else 0
    
    # 检查全局比例
    future_global_ratio = future_features.get('existingCountGlobalRatio', 0)
    
    # 检查epoch count增长
    future_epoch_count = future_features.get('epochCount_percentile', 0)
    
    # here to change the threshold
    if (avg_memory_trend > 0.5 and 
        future_global_ratio > 0.3 and 
        future_epoch_count > 0.7):
        return 1  # 泄漏
    else:
        return 0  # 正常

def record_lsan_detection(pid, timestamp, leak_bytes):
    """记录LSAN检测结果
    
    Args:
        pid: 进程ID
        timestamp: 检测时间戳
        leak_bytes: 泄漏字节数
    """
    if pid not in lsan_detection_timestamps:
        lsan_detection_timestamps[pid] = []
    
    lsan_detection_timestamps[pid].append((timestamp, leak_bytes))
    print(f"Recorded LSAN detection: PID={pid}, timestamp={timestamp}, leak_bytes={leak_bytes}")

def prepare_lsan_supervised_training_data(time_window_seconds=60):
    """基于LSAN检测结果准备监督学习训练数据
    
    Args:
        time_window_seconds: LSAN检测前多少秒的数据作为特征
    
    Returns:
        training_samples: 每个样本包含一组特征向量和LSAN检测结果作为标签
    """
    training_samples = []
    
    for pid in lsan_detection_timestamps:
        if pid not in final_features:
            continue
            
        for detection_timestamp, leak_bytes in lsan_detection_timestamps[pid]:
            # 为每次LSAN检测创建一个训练样本
            sample_features = extract_features_at_timestamp(
                pid, detection_timestamp, time_window_seconds
            )
            
            if sample_features:
                # 将leak_bytes作为标签
                # 可以是回归标签（实际泄漏字节数）或分类标签（是否泄漏）
                regression_label = leak_bytes
                classification_label = 1 if leak_bytes > 0 else 0
                
                sample = {
                    'pid': pid,
                    'detection_timestamp': detection_timestamp,
                    'features': sample_features,
                    'leak_bytes': regression_label,  # 回归标签
                    'has_leak': classification_label,  # 分类标签
                    'metadata': {
                        'time_window_seconds': time_window_seconds,
                        'num_alloc_sites': len(sample_features)
                    }
                }
                
                training_samples.append(sample)
                print(f"Created training sample: PID={pid}, features={len(sample_features)}, leak_bytes={leak_bytes}")
    
    print(f"Generated {len(training_samples)} training samples from LSAN detections")
    return training_samples

def extract_features_at_timestamp(pid, target_timestamp, time_window_seconds=60):
    """提取指定时间戳附近的特征向量
    
    Args:
        pid: 进程ID
        target_timestamp: 目标时间戳（LSAN检测时间）
        time_window_seconds: 时间窗口（秒）
    
    Returns:
        features: 特征向量字典，每个allocation site一个特征向量
    """
    if pid not in final_features:
        return {}
    
    # 将时间戳转换为epoch（假设EPOCH是秒为单位）
    target_epoch = int(target_timestamp / (EPOCH * 1e9))  # 纳秒转换为epoch
    time_window_epochs = int(time_window_seconds / EPOCH)
    
    features = {}
    
    for alloc_site_addr in final_features[pid]:
        site_features = final_features[pid][alloc_site_addr]
        
        # 找到目标时间点之前的最近epoch
        available_epochs = sorted([e for e in site_features.keys() if e <= target_epoch])
        
        if not available_epochs:
            continue
            
        # 使用最近的epoch作为当前状态
        current_epoch = available_epochs[-1]
        current_features = site_features[current_epoch]
        
        # 提取时间窗口内的时序特征
        window_start_epoch = max(0, current_epoch - time_window_epochs)
        window_epochs = [e for e in available_epochs if window_start_epoch <= e <= current_epoch]
        
        # 计算时序统计特征
        temporal_stats = calculate_temporal_statistics(site_features, window_epochs)
        
        # 合并当前特征和时序特征
        combined_features = {**current_features, **temporal_stats}
        
        features[alloc_site_addr] = combined_features
    
    return features

def calculate_temporal_statistics(site_features, window_epochs):
    """计算时间窗口内的统计特征
    
    Args:
        site_features: allocation site的所有epoch特征
        window_epochs: 时间窗口内的epoch列表
    
    Returns:
        temporal_stats: 时序统计特征
    """
    if not window_epochs:
        return {}
    
    # 收集窗口内各个指标的时序数据
    alloc_counts = []
    free_counts = []
    net_memory = []
    alloc_sizes = []
    
    for epoch in window_epochs:
        if epoch in site_features:
            features = site_features[epoch]
            alloc_counts.append(features.get('current_num_allocs', 0))
            free_counts.append(features.get('current_num_frees', 0))
            net_memory.append(features.get('current_net_memory', 0))
            alloc_sizes.append(features.get('current_avg_alloc_size', 0))
    
    # 计算统计特征
    temporal_stats = {
        # 趋势特征
        'alloc_trend': calculate_trend(alloc_counts),
        'free_trend': calculate_trend(free_counts),
        'memory_trend': calculate_trend(net_memory),
        'size_trend': calculate_trend(alloc_sizes),
        
        # 统计特征
        'alloc_mean': np.mean(alloc_counts) if alloc_counts else 0,
        'alloc_std': np.std(alloc_counts) if len(alloc_counts) > 1 else 0,
        'alloc_max': np.max(alloc_counts) if alloc_counts else 0,
        
        'memory_mean': np.mean(net_memory) if net_memory else 0,
        'memory_std': np.std(net_memory) if len(net_memory) > 1 else 0,
        'memory_max': np.max(net_memory) if net_memory else 0,
        
        # 窗口信息
        'window_length': len(window_epochs),
        'window_start_epoch': min(window_epochs) if window_epochs else 0,
        'window_end_epoch': max(window_epochs) if window_epochs else 0,
    }
    
    return temporal_stats

def get_latest_features_for_prediction(pid, alloc_site_addr, window_size=10):
    """获取最新的特征用于实时预测"""
    temporal_sequence = get_temporal_feature_sequence(pid, alloc_site_addr)
    
    if len(temporal_sequence) < window_size:
        return None
    
    # 返回最近的window_size个特征
    latest_features = temporal_sequence[-window_size:]
    
    return {
        'pid': pid,
        'alloc_site': alloc_site_addr,
        'feature_sequence': [item['features'] for item in latest_features],
        'epoch_sequence': [item['epoch'] for item in latest_features],
        'latest_epoch': latest_features[-1]['epoch']
    }

def analyze_allocation_site_trend(pid, alloc_site_addr, feature_name='memory_trend_5epoch'):
    """分析某个allocation site特定特征的长期趋势"""
    temporal_sequence = get_temporal_feature_sequence(pid, alloc_site_addr)
    
    if len(temporal_sequence) < 2:
        return None
    
    feature_values = []
    epochs = []
    
    for item in temporal_sequence:
        if feature_name in item['features']:
            feature_values.append(item['features'][feature_name])
            epochs.append(item['epoch'])
    
    if len(feature_values) < 2:
        return None
    
    # 计算长期趋势
    long_term_trend = calculate_trend(feature_values)
    
    # 计算波动性
    volatility = np.std(feature_values) if len(feature_values) > 1 else 0
    
    # 最近变化
    recent_change = feature_values[-1] - feature_values[-2] if len(feature_values) >= 2 else 0
    
    return {
        'feature_name': feature_name,
        'long_term_trend': long_term_trend,
        'volatility': volatility,
        'recent_change': recent_change,
        'current_value': feature_values[-1],
        'value_history': feature_values,
        'epoch_history': epochs,
        'analysis_timestamp': time.time()
    }

class TemporalLeakPredictor:
    """时序内存泄漏预测器"""
    
    def __init__(self, window_size=10, prediction_horizon=1):
        self.window_size = window_size
        self.prediction_horizon = prediction_horizon
        self.model = None  # 可以是LSTM、GRU或其他时序模型
        self.feature_scaler = None
        self.is_trained = False
    
    def prepare_sequences(self, training_samples):
        """准备时序训练数据"""
        X = []  # 特征序列
        y = []  # 标签
        
        for sample in training_samples:
            # 将历史特征转换为序列
            feature_sequence = []
            for features in sample['history_window']:
                # 提取所有特征值作为向量
                feature_vector = list(features.values())
                feature_sequence.append(feature_vector)
            
            X.append(feature_sequence)
            y.append(sample['label'])
        
        return np.array(X), np.array(y)
    
    def train(self, training_samples):
        """训练时序模型"""
        X, y = self.prepare_sequences(training_samples)
        
        if len(X) == 0:
            print("No training data available")
            return False
        
        # 标准化特征
        from sklearn.preprocessing import StandardScaler
        self.feature_scaler = StandardScaler()
        
        # 重塑数据用于标准化
        n_samples, n_timesteps, n_features = X.shape
        X_reshaped = X.reshape(-1, n_features)
        X_scaled = self.feature_scaler.fit_transform(X_reshaped)
        X_scaled = X_scaled.reshape(n_samples, n_timesteps, n_features)
        
        # 简单的示例：使用随机森林处理展平的时序数据
        # 在实际应用中，可以替换为LSTM等时序模型
        from sklearn.ensemble import RandomForestClassifier
        X_flattened = X_scaled.reshape(n_samples, -1)
        
        self.model = RandomForestClassifier(n_estimators=100, random_state=42)
        self.model.fit(X_flattened, y)
        
        self.is_trained = True
        return True
    
    def predict_leak_probability(self, pid, alloc_site_addr):
        """预测特定allocation site的泄漏概率"""
        if not self.is_trained:
            return None
        
        # 获取最新特征序列
        latest_data = get_latest_features_for_prediction(pid, alloc_site_addr, self.window_size)
        
        if latest_data is None:
            return None
        
        # 准备预测数据
        feature_sequence = []
        for features in latest_data['feature_sequence']:
            feature_vector = list(features.values())
            feature_sequence.append(feature_vector)
        
        X = np.array([feature_sequence])
        
        # 标准化
        n_samples, n_timesteps, n_features = X.shape
        X_reshaped = X.reshape(-1, n_features)
        X_scaled = self.feature_scaler.transform(X_reshaped)
        X_scaled = X_scaled.reshape(n_samples, n_timesteps, n_features)
        
        # 预测
        X_flattened = X_scaled.reshape(n_samples, -1)
        leak_probability = self.model.predict_proba(X_flattened)[0][1]
        
        return {
            'pid': pid,
            'alloc_site': alloc_site_addr,
            'leak_probability': leak_probability,
            'prediction_epoch': latest_data['latest_epoch'] + self.prediction_horizon,
            'based_on_epochs': latest_data['epoch_sequence'],
            'confidence': self._calculate_confidence(latest_data['feature_sequence']),
            'prediction_timestamp': time.time()
        }
    
    def _calculate_confidence(self, feature_sequence):
        """计算预测置信度"""
        # 简单的置信度计算，基于特征稳定性
        if len(feature_sequence) < 2:
            return 0.5
        
        # 计算特征变化的稳定性
        feature_arrays = np.array([list(f.values()) for f in feature_sequence])
        feature_stds = np.std(feature_arrays, axis=0)
        avg_stability = 1.0 / (1.0 + np.mean(feature_stds))
        
        return min(max(avg_stability, 0.1), 0.9)
    
    def batch_predict_all_sites(self, pid):
        """批量预测某个进程的所有allocation sites"""
        if pid not in final_features:
            return []
        
        predictions = []
        for alloc_site_addr in final_features[pid]:
            prediction = self.predict_leak_probability(pid, alloc_site_addr)
            if prediction is not None:
                predictions.append(prediction)
        
        # 按泄漏概率排序
        predictions.sort(key=lambda x: x['leak_probability'], reverse=True)
        
        return predictions

def export_temporal_features_for_analysis(output_file="temporal_features.csv"):
    """导出时序特征数据用于分析"""
    import pandas as pd
    
    all_records = []
    
    for pid in final_features:
        for alloc_site_addr in final_features[pid]:
            for epoch in final_features[pid][alloc_site_addr]:
                features = final_features[pid][alloc_site_addr][epoch]
                
                record = {
                    'pid': pid,
                    'alloc_site': alloc_site_addr,
                    'epoch': epoch,
                    **features  # 展开所有特征
                }
                
                all_records.append(record)
    
    df = pd.DataFrame(all_records)
    df.to_csv(output_file, index=False)
    print(f"Exported {len(all_records)} records to {output_file}")
    
    return df

# 使用示例和测试函数
def example_temporal_analysis():
    """时序分析使用示例"""
    
    # 1. 获取某个allocation site的时序特征
    pid = 1234  # 示例PID
    alloc_site_addr = 0x7fff12345678  # 示例地址
    
    print("=== 时序特征序列分析 ===")
    temporal_sequence = get_temporal_feature_sequence(pid, alloc_site_addr)
    if temporal_sequence:
        print(f"Found {len(temporal_sequence)} epochs for site {alloc_site_addr}")
        for item in temporal_sequence[-3:]:  # 显示最近3个epoch
            print(f"Epoch {item['epoch']}: memory_trend={item['features'].get('memory_trend_5epoch', 0):.3f}")
    
    # 2. 趋势分析
    print("\n=== 趋势分析 ===")
    trend_analysis = analyze_allocation_site_trend(pid, alloc_site_addr, 'memory_trend_5epoch')
    if trend_analysis:
        print(f"Long-term trend: {trend_analysis['long_term_trend']:.3f}")
        print(f"Volatility: {trend_analysis['volatility']:.3f}")
        print(f"Recent change: {trend_analysis['recent_change']:.3f}")
    
    # 3. 准备训练数据
    print("\n=== 准备时序训练数据 ===")
    training_samples = prepare_temporal_training_data(window_size=5, prediction_horizon=1)
    print(f"Generated {len(training_samples)} training samples")
    
    # 4. 训练时序预测模型
    print("\n=== 训练时序预测模型 ===")
    predictor = TemporalLeakPredictor(window_size=5, prediction_horizon=1)
    if len(training_samples) > 10:  # 确保有足够的训练数据
        success = predictor.train(training_samples)
        if success:
            print("Model trained successfully!")
            
            # 5. 进行预测
            print("\n=== 进行泄漏预测 ===")
            prediction = predictor.predict_leak_probability(pid, alloc_site_addr)
            if prediction:
                print(f"Leak probability: {prediction['leak_probability']:.3f}")
                print(f"Confidence: {prediction['confidence']:.3f}")
                print(f"Based on epochs: {prediction['based_on_epochs']}")
            
            # 6. 批量预测所有sites
            print("\n=== 批量预测 ===")
            all_predictions = predictor.batch_predict_all_sites(pid)
            print(f"Predicted {len(all_predictions)} sites")
            for pred in all_predictions[:3]:  # 显示前3个高风险sites
                print(f"Site {pred['alloc_site']}: {pred['leak_probability']:.3f}")
    
    # 7. 导出数据用于进一步分析
    print("\n=== 导出时序数据 ===")
    if final_features:
        df = export_temporal_features_for_analysis("temporal_features.csv")
        print(f"Exported data shape: {df.shape}")

if __name__ == "__main__":
    # 运行示例（仅当直接执行此文件时）
    example_temporal_analysis()

# extract features of the current state
def extract_features(alloc_site: AllocSite, current_epoch):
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

def process_alloc_event_and_extract_features(alloc_event, mem_state):
    """
    处理分配事件并提取特征的简化接口
    
    Args:
        alloc_event: AllocEvent对象
        mem_state: 内存状态列表（用于兼容性，但在时序架构中不直接使用）
        
    Returns:
        dict: 提取的特征字典，如果无法提取则返回None
    """
    try:
        # 处理事件以创建/更新AllocSite
        pid = alloc_event.pid
        site = alloc_event.addr
        alloc_type = getattr(alloc_event, 'alloc_type', MALLOC)
        
        # 确保进程存在（简化版本）
        if pid not in final_features:
            final_features[pid] = {}
        
        # 确保站点存在
        if site not in final_features[pid]:
            final_features[pid][site] = {}
            
        # 为简化测试，创建一个虚拟的AllocSite（实际应用中会通过data_processing创建）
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
            current_alloc_site.epochs[current_epoch]["size_free"] += alloc_event.size
        
        # 提取特征
        features = extract_features(current_alloc_site, current_epoch)
        
        # 存储到final_features结构中
        if features:
            final_features[pid][site][current_epoch] = features
        
        return features
        
    except Exception as e:
        print(f"Error in process_alloc_event_and_extract_features: {e}")
        return None

# 为了兼容性，创建一个别名 - 用于sampler文件
def extract_features_from_event(alloc_event, mem_state):
    """兼容性函数别名，供sampler文件使用"""
    return process_alloc_event_and_extract_features(alloc_event, mem_state)

def calculate_epoch(start, end):
    return int((end - start) / EPOCH)

# initialize or update the process data
def data_processing(event, mem_state, target_processes, leak_bytes=-1):
    alloc_event = AllocEvent(event, mem_state) 
    site = alloc_event.alloc_site
    pid = alloc_event.pid
    alloc_type = alloc_event.alloc_type
    start_timestamp = target_processes[pid].start_timestamp

    # get current process
    if pid not in alloc_sites.keys():
        # create a new alloc site list for this pid
        alloc_sites[pid] = {}

    current_process = alloc_sites[pid]

    if alloc_type != FREE:
        # get currennt alloc site
        if site not in current_process.keys():
            alloc_sites[pid][site] = AllocSite(site, alloc_type, pid, start_timestamp)

        current_alloc_site: AllocSite = alloc_sites[pid][site]

        # calculate current epoch
        epoch = calculate_epoch(start_timestamp, alloc_event.timestamp)
        # get current epoch
        if epoch not in current_alloc_site.epochs.keys():
            # create a new epoch
            current_alloc_site.epochs[epoch] = {
                "num_allocs": 0,
                "num_frees": 0,
                "size_alloc": 0,
                "size_free": 0,
                "lifetime_free": 0,  # lifetimeFree is not applicable for alloc events
            }

        current_epoch = current_alloc_site.epochs[epoch]
        current_epoch["num_allocs"] += 1
        current_epoch["size_alloc"] += alloc_event.size

    else:
        # 对于 FREE 类型的事件，寻找配对的分配事件
        site = alloc_event.paired_alloc.addr if alloc_event.paired_alloc else 0
        if not site or not site in current_process.keys():
            # 如果没有找到配对的分配事件，则忽略这个 FREE 事件
            return
        current_alloc_site = alloc_sites[pid][site]

        # 更新当前 epoch
        epoch = calculate_epoch(start_timestamp, alloc_event.timestamp)
        if epoch not in current_alloc_site.epochs.keys():
            current_alloc_site.epochs[epoch] = {
                "num_allocs": 0,
                "num_frees": 0,
                "size_alloc": 0,
                "size_free": 0,
                "lifetime_free": 0,  # lifetimeFree is not applicable for alloc events
            }

        current_epoch = current_alloc_site.epochs[epoch]

        current_epoch["num_frees"] += 1
        current_epoch["size_free"] += alloc_event.size

        # inc the lifetimeFree
        start_epoch = calculate_epoch(start_timestamp, alloc_event.paired_alloc.timestamp)
        end_epoch = calculate_epoch(start_timestamp, alloc_event.timestamp)
        current_epoch["lifetime_free"] += (end_epoch - start_epoch)

    # extract the features and save to final_features
    features = extract_features(current_alloc_site, epoch)
    
    # 保存特征到 final_features[pid][alloc_site][epoch] 结构
    if pid not in final_features:
        final_features[pid] = {}
    
    if site not in final_features[pid]:
        final_features[pid][site] = {}
    
    final_features[pid][site][epoch] = features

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
