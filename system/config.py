import signal

LARGE_BLOCK_THRESHOLD = 1024

# define alloc types
MALLOC = 0
CALLOC = 1
REALLOC = 2
FREE = 3
OTHER = 4

# define epoch length
EPOCH = 10_000_000  # 10 milisecond as an epoch
# define lsan check signal
LSAN_CHECK_SIGNAL = signal.SIGRTMIN + 1

alloc_types = [
    "MALLOC",
    "CALLOC",
    "REALLOC",
    "FREE",
    "OTHER"
]

# This is the single source of truth for feature order and content.
ALL_FEATURE_NAMES = [
    # Instantaneous Features (11)
    'current_num_allocs',
    'current_num_frees',
    'current_size_alloc',
    'current_size_free',
    'current_lifetime_free',
    'current_alloc_free_ratio',
    'current_size_ratio',
    'current_avg_alloc_size',
    'current_net_memory',
    'current_net_objects',
    'current_avg_lifetime',

    # Window Features (16)
    'alloc_trend_in_window',
    'free_trend_in_window',
    'memory_trend_in_window',
    'object_trend_in_window',
    'alloc_volatility_in_window',
    'memory_volatility_in_window',
    'avg_allocs_in_window',
    'max_allocs_in_window',
    'avg_net_memory_in_window',
    'max_net_memory_in_window',
    'total_allocs_in_window',
    'total_frees_in_window',
    'window_alloc_free_ratio',
    'window_size_ratio',

    # net memory相关特征
    'positive_net_mem_epochs_ratio',
    'zero_alloc_epochs_ratio',

    # Peak and Extremity Features
    'max_positive_net_memory_in_window',
    'peak_to_avg_net_memory_ratio',
    'peak_to_ave_allocs_ratio',

    # Global & Cumulative Features (11)
    'existingCountGlobalRatio',
    'existingSizeGlobalRatio',
    'epochCountGap',
    'epochCount_percentile',
    'relative_activity',
    'global_outlier_score',
    'cumulative_allocs',
    'cumulative_frees',
    'cumulative_net_objects',
    'cumulative_net_size',
    'active_epoch_count',
]

# dynamic list of some key parameters in data processing and model training, might change during different experiments
BEST_PARAMETERS = {
    'test_benches': [],
    'window_size': 0,
}
