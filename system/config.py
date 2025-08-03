LARGE_BLOCK_THRESHOLD = 1024

# define alloc types
MALLOC = 0
CALLOC = 1
REALLOC = 2
FREE = 3
OTHER = 4

# define epoch length
EPOCH = 1000_000  # 1 milisecond as an epoch

alloc_types = [
    "MALLOC",
    "CALLOC",
    "REALLOC",
    "FREE",
    "OTHER"
]

PROPHET_FEATURE_NAMES = [
    # 基础即时指标
    'current_num_allocs',
    'current_num_frees',
    'current_size_alloc',
    'current_size_free',
    'current_lifetime_free',
    
    # 衍生即时特征
    'current_alloc_free_ratio',
    'current_size_ratio',
    'current_avg_alloc_size',
    'current_net_memory',
    'current_net_objects',

    # 值得商榷的特征
    'current_avg_lifetime',
]

ALL_FEATURE_NAMES = [
    # 基础即时指标
    'current_num_allocs',
    'current_num_frees',
    'current_size_alloc',
    'current_size_free',
    'current_lifetime_free',
    
    # 衍生即时特征
    'current_alloc_free_ratio',
    'current_size_ratio',
    'current_avg_alloc_size',
    'current_net_memory',
    'current_net_objects',

    # 值得商榷的特征
    'current_avg_lifetime',

    # 趋势特征
    'alloc_trend_5epoch',
    'free_trend_5epoch',
    'memory_trend_5epoch',
    'object_trend_5epoch',
    
    # 波动性特征
    'alloc_volatility_5epoch',
    'memory_volatility_5epoch',
    
    # 统计特征
    'avg_allocs_5epoch',
    'max_allocs_5epoch',
    'avg_net_memory_5epoch',
    'max_net_memory_5epoch',
    'total_allocs_5epoch',
    'total_frees_5epoch',
    
    # 变化率特征
    'alloc_acceleration_5epoch',
    'memory_acceleration_5epoch',
    
    # 窗口内平衡特征
    'window_alloc_free_ratio',
    'window_size_ratio',

    # 论文中的全局特征
    'existingCountGlobalRatio',
    'existingSizeGlobalRatio',
    'epochCountGap',
    
    # 扩展的全局特征
    'epochCount_percentile',
    'relative_activity',
    'global_outlier_score',
]
