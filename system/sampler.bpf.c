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
    char comm[256];              // Process name
    u64 size;                   // Size of the allocation
    u64 timestamp;              // Timestamp of the event
    void* addr;                 // Address of the allocated memory

    void* prev_ptr;             // Pointer to the previous memory block's addr (for realloc)
} alloc_data_t;

// 定义存储上下文的结构
struct alloc_ctx {
    void* prev_ptr;     // 上一个分配的指针 (用于 realloc)
    size_t size;        // 存储 malloc 的 size 参数
    u64 timestamp;      // 入口时间戳
};

struct process_info {
    u64 pid;
    u64 start_timestamp;
    int is_end;
};

BPF_HASH(mem_in_use, u64, struct data_t, 1024);                                 // 存储仍在使用的内存片，以内存地址为key
BPF_HASH(latest_alloc, u64, struct alloc_ctx, 4096);                            // 存储每个线程最近一次 malloc 的上下文，以pid_tgid 为 key
BPF_HASH(latest_suspected_pool_alloc, u64, struct data_t, 64);                  // 最近一次疑内存池分配时间，以pid_tgid为key
BPF_HASH(alloc_events, u64, struct data_t, 4096);                               // 存储分配事件，以时间戳和 pid 组合为 key
BPF_HASH(target_processes, u64, struct process_info, 4096);                     // pid of the target process, pid as key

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

    latest_alloc.update(&pid_tgid, &ctx_data);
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
    struct alloc_ctx *ctx_data = latest_alloc.lookup(&pid_tgid);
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
    data.prev_ptr = (void*)addr;    // 更新prev_ptr与addr相同，防止realloc误删mem_in_use中的数据

    // 根据内存分配大小，判断是否为可疑内存池分配
    if (data.size % 4096 == 0) {
        // 如果是可疑内存池分配，记录时间戳
        latest_suspected_pool_alloc.update(&pid_tgid, &data);
    }

    // 判断最近一次可疑内存池分配与这一次分配的地址之差，如果等于4112，那么说明那次分配的确是内存池分配
    u64 offset = 4112;
    struct data_t *suspected_data = latest_suspected_pool_alloc.lookup((u64*) &pid_tgid);
    if (!suspected_data) {  // 找不到可疑内存池分配
        return 0;
    }

    if ((u64) (data.addr - suspected_data->addr) == offset) {
        // 删除mem_in_use, alloc_events, latest_alloc,latest_suspected_pool_alloc中所有有关内存池分配的信息
        mem_in_use.delete((u64*) &suspected_data->addr);
        latest_alloc.delete(&pid_tgid);
        latest_suspected_pool_alloc.delete(&pid_tgid);
        u64 key = suspected_data->timestamp << 32 | suspected_data->pid;
        alloc_events.delete(&key);
    }

    alloc_events.update(&key, &data);
    mem_in_use.update((u64*) &addr, &data); // 更新内存使用情况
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
    
    latest_alloc.update(&pid_tgid, &ctx_data);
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
    struct alloc_ctx *ctx_data = latest_alloc.lookup(&pid_tgid);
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
    data.prev_ptr = (void*)addr;    // 更新prev_ptr与addr相同，防止realloc误删mem_in_use中的数据

     // 根据内存分配大小，判断是否为可疑内存池分配
    if (data.size % 4096 == 0) {
        // 如果是可疑内存池分配，记录时间戳
        latest_suspected_pool_alloc.update(&pid_tgid, &data);
    }

    // 判断最近一次可疑内存池分配与这一次分配的地址之差，如果等于4112，那么说明那次分配的确是内存池分配
    u64 offset = 4112;
    struct data_t *suspected_data = latest_suspected_pool_alloc.lookup((u64*) &pid_tgid);
    if (!suspected_data) {  // 找不到可疑内存池分配
        return 0;
    }

    if ((u64) (data.addr - suspected_data->addr) == offset) {
        // 删除mem_in_use, alloc_events, latest_alloc,latest_suspected_pool_alloc中所有有关内存池分配的信息
        mem_in_use.delete((u64*) &suspected_data->addr);
        latest_alloc.delete(&pid_tgid);
        latest_suspected_pool_alloc.delete(&pid_tgid);
        u64 key = suspected_data->timestamp << 32 | suspected_data->pid;
        alloc_events.delete(&key);
    }

    alloc_events.update(&key, &data);
    mem_in_use.update((u64*) &addr, &data); // 更新内存使用情况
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

    // 获取正在使用的内存块的信息
    struct data_t *prev_data = mem_in_use.lookup((u64*) &ptr);
    if (!prev_data) {
        return 0; // 如果没有找到之前的内存块，则不处理
    }

    // 存储上下文
    struct alloc_ctx ctx_data = {
        .prev_ptr = ptr, // 保存上一个分配的指针
        .size = new_size + prev_data->size, // realloc 的 size 是新旧大小之和
        .timestamp = bpf_ktime_get_ns()
    };
    
    latest_alloc.update(&pid_tgid, &ctx_data);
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
    struct alloc_ctx *ctx_data = latest_alloc.lookup(&pid_tgid);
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
    data.size = ctx_data->size;
    data.timestamp = timestamp;
    data.addr = (void*)addr;
    data.prev_ptr = ctx_data->prev_ptr; // 保存上一个分配的指针

    // 如果整个内存块被重新分配地址，需要删除mem_in_use中的旧管理结构，因为free_enter不会捕获realloc内部的free
    if (data.prev_ptr != data.addr) {
        mem_in_use.delete((u64*) &data.prev_ptr);
    }

    // 根据内存分配大小，判断是否为可疑内存池分配
    if (data.size % 4096 == 0) {
        // 如果是可疑内存池分配，记录时间戳
        latest_suspected_pool_alloc.update(&pid_tgid, &data);
    }

    // 判断最近一次可疑内存池分配与这一次分配的地址之差，如果等于4112，那么说明那次分配的确是内存池分配
    u64 offset = 4112;
    struct data_t *suspected_data = latest_suspected_pool_alloc.lookup((u64*) &pid_tgid);
    if (!suspected_data) {  // 找不到可疑内存池分配
        return 0;
    }

    if ((u64) (data.addr - suspected_data->addr) == offset) {
        // 删除mem_in_use, alloc_events, latest_alloc,latest_suspected_pool_alloc中所有有关内存池分配的信息
        mem_in_use.delete((u64*) &suspected_data->addr);
        latest_alloc.delete(&pid_tgid);
        latest_suspected_pool_alloc.delete(&pid_tgid);
        u64 key = suspected_data->timestamp << 32 | suspected_data->pid;
        alloc_events.delete(&key);
    }

    alloc_events.update(&key, &data);
    mem_in_use.update((u64*) &addr, &data); // 更新内存使用情况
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
    mem_in_use.delete((u64*) &addr); // 删除内存使用情况

    return 0;
}