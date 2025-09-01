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
# define window size
WINDOW_SIZE = 7
# define n factor for random free
RANDOM_FREE_N_FACTOR = 32
# define trainntest dump
TRAINNTEST_DUMP = False

alloc_types = [
    "MALLOC",
    "CALLOC",
    "REALLOC",
    "FREE",
    "OTHER"
]

# This is the single source of truth for feature order and content.
ALL_FEATURE_NAMES = [
    # Instantaneous Features (2)
    # 平衡特征
    'current_alloc_free_ratio',
    'current_size_ratio',

    # Window Features (11)
    # 趋势特征
    'alloc_trend_in_window',
    'free_trend_in_window',
    'memory_trend_in_window',
    'object_trend_in_window',
    # 波动特征
    'alloc_volatility_in_window',
    'memory_volatility_in_window',
    # 平衡特征
    'window_alloc_free_ratio',
    'window_size_ratio',
    # 增量特征
    'positive_net_mem_epochs_ratio_in_window',
    'zero_alloc_epochs_ratio_in_window',
    'lifetime_free_ratio_in_window',
    # 峰值特征
    'peak_to_avg_net_memory_ratio_in_window',
    'peak_to_ave_allocs_ratio_in_window',
    'peak_to_ave_lifetime_free_ratio_in_window',
]

# dynamic variables
## dynamic list of some key parameters in data processing and model training, might change during different experiments
BEST_PARAMETERS = {
    'test_benches': [],
    'window_size': 0,
}

# dynamic list of model artifacts trained in one experiment
MODEL_ARTIFACTS = []
