#include <linux/bpf.h>
#include <linux/ptrace.h>
#include <linux/types.h>
#include <linux/sched.h>
#include <linux/slab.h>

struct data_t {
    enum type {
        MALLOC,       // malloc
        CALLOC,       // calloc
        REALLOC,      // realloc
        FREE,        // kfree    
        OTHER,                  // Other types of allocations
    } alloc_type;               // Type of allocation

    u32 pid;                    // Process ID
    char comm[64];              // Process name
    u64 size;                   // Size of the allocation
    u64 timestamp;              // Timestamp of the event
    void* addr;                 // Address of the allocated memory
} alloc_data_t;

// 定义存储上下文的结构
struct alloc_ctx {
    size_t size;        // 存储 malloc 的 size 参数
    u64 timestamp;      // 入口时间戳
};

BPF_HASH(current_alloc, u64, struct alloc_ctx, 1024);     // 存储每个线程最近一次 malloc 的上下文，以pid_tgid 为 key
BPF_HASH(alloc_events, u64, struct data_t, 1024);
BPF_HASH(target_processes, u64, u32, 64);                   // pid of the target process

// malloc 入口探针
int malloc_entry(struct pt_regs *ctx, size_t size) {
    // 获取线程ID (PID+TID)
    u64 pid_tgid = bpf_get_current_pid_tgid();
    int pid = pid_tgid >> 32;

    u64 pid_key = (u64) pid;
    // 只处理目标进程
    if (pid == 0 || !target_processes.lookup((u64*) &pid_key)) {
        return 0;
    }
    
    // 存储上下文
    struct alloc_ctx ctx_data = {
        .size = size,
        .timestamp = bpf_ktime_get_ns()
    };
    
    current_alloc.update(&pid_tgid, &ctx_data);
    return 0;
}

// malloc_ret's return probe to collect data
int malloc_ret(struct pt_regs *ctx) {
    u64 pid_tgid = bpf_get_current_pid_tgid();
    u32 pid = pid_tgid >> 32;
    
    u64 pid_key = (u64) pid;
    // 只处理目标进程
    if (pid == 0 || !target_processes.lookup((u64*) &pid_key)) {
        return 0;
    }
    
    // 查找存储的上下文
    struct alloc_ctx *ctx_data = current_alloc.lookup(&pid_tgid);
    if (!ctx_data) {
        return 0; // 未找到上下文
    }
    
    struct data_t data = {};
    bpf_get_current_comm(&data.comm, sizeof(data.comm));
    unsigned long addr = PT_REGS_RC(ctx);
    u64 timestamp = ctx_data->timestamp;
    u64 key = timestamp << 32 | pid;

    // 填充数据结构
    data.pid = pid;
    data.alloc_type = MALLOC;
    data.size = ctx_data->size;
    data.timestamp = timestamp;
    data.addr = (void*)addr;

    alloc_events.update(&key, &data);
    return 0;
}

// calloc 入口探针
int calloc_entry(struct pt_regs *ctx, size_t n, size_t size) {
    // 获取线程ID (PID+TID)
    u64 pid_tgid = bpf_get_current_pid_tgid();
    int pid = pid_tgid >> 32;

    u64 pid_key = (u64) pid;
    // 只处理目标进程
    if (pid == 0 || !target_processes.lookup((u64*) &pid_key)) {
        return 0;
    }

    // 存储上下文
    struct alloc_ctx ctx_data = {
        .size = n * size,
        .timestamp = bpf_ktime_get_ns()
    };
    
    current_alloc.update(&pid_tgid, &ctx_data);
    return 0;
}

// calloc_ret's return probe to collect data
int calloc_ret(struct pt_regs *ctx) {
    u64 pid_tgid = bpf_get_current_pid_tgid();
    u32 pid = pid_tgid >> 32;
    
    u64 pid_key = (u64) pid;
    // 只处理目标进程
    if (pid == 0 || !target_processes.lookup((u64*) &pid_key)) {
        return 0;
    }
    
    // 查找存储的上下文
    struct alloc_ctx *ctx_data = current_alloc.lookup(&pid_tgid);
    if (!ctx_data) {
        return 0; // 未找到上下文
    }
    
    struct data_t data = {};
    bpf_get_current_comm(&data.comm, sizeof(data.comm));
    unsigned long addr = PT_REGS_RC(ctx);
    u64 timestamp = ctx_data->timestamp;
    u64 key = timestamp << 32 | pid;

    // 填充数据结构
    data.pid = pid;
    data.alloc_type = CALLOC;
    data.size = ctx_data->size;
    data.timestamp = timestamp;
    data.addr = (void*)addr;

    alloc_events.update(&key, &data);
    return 0;
}

// realloc 入口探针
int realloc_entry(struct pt_regs *ctx, void *ptr, size_t new_size) {
    // 获取线程ID (PID+TID)
    u64 pid_tgid = bpf_get_current_pid_tgid();
    int pid = pid_tgid >> 32;

    u64 pid_key = (u64) pid;
    // 只处理目标进程
    if (pid == 0 || !target_processes.lookup((u64*) &pid_key)) {
        return 0;
    }

    // 存储上下文
    struct alloc_ctx ctx_data = {
        .size = new_size,
        .timestamp = bpf_ktime_get_ns()
    };
    
    current_alloc.update(&pid_tgid, &ctx_data);
    return 0;
}

// realloc_ret's return probe to collect data
int realloc_ret(struct pt_regs *ctx) {
    u64 pid_tgid = bpf_get_current_pid_tgid();
    u32 pid = pid_tgid >> 32;
    
    u64 pid_key = (u64) pid;
    // 只处理目标进程
    if (pid == 0 || !target_processes.lookup((u64*) &pid_key)) {
        return 0;
    }
    
    // 查找存储的上下文
    struct alloc_ctx *ctx_data = current_alloc.lookup(&pid_tgid);
    if (!ctx_data) {
        return 0; // 未找到上下文
    }
    
    struct data_t data = {};
    bpf_get_current_comm(&data.comm, sizeof(data.comm));
    unsigned long addr = PT_REGS_RC(ctx);
    u64 timestamp = ctx_data->timestamp;
    u64 key = timestamp << 32 | pid;

    // 填充数据结构
    data.pid = pid;
    data.alloc_type = REALLOC;
    data.size = ctx_data->size + data.size;
    data.timestamp = timestamp;
    data.addr = (void*)addr;

    alloc_events.update(&key, &data);
    return 0;
}

int free_enter(struct pt_regs *ctx) {
    // Check if the current process is in the target list
    u32 pid = bpf_get_current_pid_tgid() >> 32;
    u64 pid_key = (u64) pid;
    if (pid == 0 || !target_processes.lookup((u64*) &pid_key)) {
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