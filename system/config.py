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
