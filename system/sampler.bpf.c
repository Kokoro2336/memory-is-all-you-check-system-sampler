#include <linux/bpf.h>
#include <linux/ptrace.h>
#include <linux/types.h>
#include <linux/sched.h>
#include <linux/slab.h>

struct data_t {
    enum type {
        MALLOC,             // malloc
        FREE,               // free    
    } alloc_type;           // Type of allocation

    u32 pid;                // Process ID
    char comm[64];          // Process name
    gfp_t gfp_flags;        // GFP flags
    u64 size;               // Size of the allocation
    u64 timestamp;          // Timestamp of the event
    void* addr;             // Address of the allocated memory
} alloc_data_t;

BPF_STACK_TRACE(stack_traces, 1024);
BPF_HASH(alloc_events, u64, struct data_t, 1024);
BPF_HASH(cache_sizes, u64, size_t, 1024);               // Cache sizes for kmem_cache_alloc
BPF_ARRAY(target_processes, u32, 64);                    // pid of the target process

// kmem_cache_alloc's enter probe to get cache_sizes
int kmem_cache_alloc_enter(struct pt_regs *ctx, struct kmem_cache *cachep, gfp_t flags) {
    u64 pid_tgid = bpf_get_current_pid_tgid();
    u32 pid = pid_tgid >> 32;
    
    // 只处理目标进程
    if (pid == 0 || !target_processes.lookup(&pid)) {
        return 0;
    }
    
    // 读取缓存大小 - 需要根据内核版本调整偏移量
    size_t size = 0;
    long offset = 0x30; // Linux 5.15中size字段的偏移
    bpf_probe_read(&size, sizeof(size), (void*)((long)cachep + offset));
    
    // 存储缓存大小供返回探针使用
    cache_sizes.update(&pid_tgid, &size);
    return 0;
}

// kmem_cache_alloc's return probe to collect data
int kmem_cache_alloc_ret(struct pt_regs *ctx) {
    u64 pid_tgid = bpf_get_current_pid_tgid();
    u32 pid = pid_tgid >> 32;
    
    // 只处理目标进程
    if (pid == 0 || !target_processes.lookup(&pid)) {
        return 0;
    }
    
    // 获取之前存储的缓存大小
    size_t *size_ptr = cache_sizes.lookup(&pid_tgid);
    if (!size_ptr) {
        return 0; // 无入口记录
    }
    
    struct data_t data = {};
    bpf_get_current_comm(&data.comm, sizeof(data.comm));
    unsigned long addr = PT_REGS_RC(ctx);
    u64 timestamp = bpf_ktime_get_ns();
    u64 key = timestamp << 32 | pid;

    // 填充数据结构
    data.pid = pid;
    data.alloc_type = MALLOC; 
    data.gfp_flags = PT_REGS_PARM2(ctx); // gfp_flags是第二个参数
    data.size = *size_ptr;
    data.timestamp = timestamp;
    data.addr = (void*)addr;

    alloc_events.update(&key, &data);
    cache_sizes.delete(&pid_tgid); // 清理临时数据
    return 0;
}

// Function to handle vmalloc events
int vmalloc_ret(struct pt_regs *ctx) {
    // Check if the current process is in the target list
    u32 pid = bpf_get_current_pid_tgid() >> 32;
    if (pid == 0 || !target_processes.lookup(&pid)) {
        return 0; // Skip if the current process is not a target
    }

    struct data_t data = {};

    size_t size = PT_REGS_PARM1(ctx);
    bpf_get_current_comm(&data.comm, sizeof(data.comm));
    unsigned long addr = PT_REGS_RC(ctx);
    u64 timestamp = bpf_ktime_get_ns();
    u64 key = timestamp << 32 | pid;

    // catch the current process ID and name
    data.pid = pid,
    data.alloc_type = MALLOC, 
    data.size = size,
    data.timestamp = timestamp,
    data.addr = (void*) addr,

    alloc_events.update(&key, &data);

    return 0;
}

int kmem_cache_free_enter(struct pt_regs *ctx) {
    // Check if the current process is in the target list
    u32 pid = bpf_get_current_pid_tgid() >> 32;
    if (pid == 0 || !target_processes.lookup(&pid)) {
        return 0; // Skip if the current process is not a target
    }

    struct data_t data = {};

    unsigned long addr = PT_REGS_PARM2(ctx);
    bpf_get_current_comm(&data.comm, sizeof(data.comm));
    u64 timestamp = bpf_ktime_get_ns();
    u64 key = timestamp << 32 | pid;

    // catch the current process ID and name
    data.pid = pid,
    data.alloc_type = FREE,
    data.addr = (void*) addr,
    data.timestamp = timestamp,

    alloc_events.update(&key, &data);

    return 0;
}

int vfree_enter(struct pt_regs *ctx) {
    // Check if the current process is in the target list
    u32 pid = bpf_get_current_pid_tgid() >> 32;
    if (pid == 0 || !target_processes.lookup(&pid)) {
        return 0; // Skip if the current process is not a target
    }

    struct data_t data = {};

    unsigned long addr = PT_REGS_PARM1(ctx);
    bpf_get_current_comm(&data.comm, sizeof(data.comm));
    u64 timestamp = bpf_ktime_get_ns();
    u64 key = timestamp << 32 | pid;

    // catch the current process ID and name
    data.pid = pid,
    data.alloc_type = FREE,
    data.addr = (void*) addr,
    data.timestamp = timestamp,

    alloc_events.update(&key, &data);

    return 0;
}