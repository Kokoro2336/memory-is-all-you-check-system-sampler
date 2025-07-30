#include <linux/bpf.h>
#include <linux/ptrace.h>
#include <linux/types.h>
#include <linux/sched.h>
#include <linux/slab.h>
#include <uapi/linux/bpf.h>

// LSAN detection signal (SIGRTMIN+1 = 35)
#define LSAN_DETECTION_SIGNAL (34 + 1)  // SIGRTMIN is typically 34
#define LSAN_RUNNING 1
#define LSAN_IDLE 0
#define CHECK_FREQUENCY 5

struct data_t {
    enum type {
        MALLOC,                 // malloc
        CALLOC,                 // calloc
        REALLOC,                // realloc
        FREE,                   // kfree    
        OTHER,                  // Other types of allocations
    } alloc_type;               // Type of allocation

    u32 pid;                    // Process ID
    char comm[256];             // Process name
    u64 size;                   // Size of the allocation
    u64 timestamp;              // Timestamp of the event
    void* addr;                 // Address of the allocated memory
    void* alloc_site;           // address of the allocation site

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
    u32 lsan_running;
};

struct lsan_result {
    u32 pid;
    u32 processed;  // 0: 未处理, 1: 已处理
    u64 leak_bytes;
};

BPF_HASH(mem_in_use, u64, struct data_t, 1024);                                 // 存储仍在使用的内存片，以内存地址为key
BPF_HASH(latest_alloc, u64, struct alloc_ctx, 4096);                            // 存储每个线程最近一次 malloc 的上下文，以pid_tgid 为 key
BPF_HASH(alloc_events, u64, struct data_t, 4096);                               // 存储分配事件，以时间戳和 pid 组合为 key
BPF_HASH(target_processes, u64, struct process_info, 4096);                     // pid of the target process, pid as key
BPF_HASH(alloc_counter, u64, u32, 1024);                                        // 分配计数器，用于延迟检测，以 pid 为 key
BPF_HASH(lsan_output, u64, struct lsan_result, 1024);                           // LSAN检测结果，以 pid 为 key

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

    struct process_info *process_i = target_processes.lookup(&pid_key);
    if (!process_i || process_i->lsan_running == LSAN_RUNNING) {
        return 0; // 如果LSAN正在运行，则不处理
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
    
    struct process_info *process_i = target_processes.lookup(&pid_key);
    if (!process_i || process_i->lsan_running == LSAN_RUNNING) {
        return 0; // 如果LSAN正在运行，则不处理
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
    data.alloc_site = (void*) PT_REGS_IP(ctx); // 保存分配点的地址

    if (data.size % 4096 == 0) {
        return 0; // 忽略大于4096字节的分配，因为大概率就是缓冲区分配或者其它系统的分配
    }

    alloc_events.update(&key, &data);
    mem_in_use.update((u64*) &addr, &data); // 更新内存使用情况

    // 延迟检测机制：每N次分配才触发一次LSAN检测
    u32 *counter = alloc_counter.lookup(&pid_key);
    u32 count = counter ? (*counter + 1) : 1;
    alloc_counter.update(&pid_key, &count);
    
    // 每100次分配触发一次检测
    if (count % CHECK_FREQUENCY == 0) {
        int ret = bpf_send_signal(LSAN_DETECTION_SIGNAL);
        if (ret < 0) {
            bpf_trace_printk("Failed to send LSAN signal to PID: %d, error: %d\n", pid, ret);
        } else {
            bpf_trace_printk("LSAN signal sent to PID: %d successfully (count: %d)\n", pid, count);
        }
    }
    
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

    struct process_info *process_i = target_processes.lookup(&pid_key);
    if (!process_i || process_i->lsan_running == LSAN_RUNNING) {
        return 0; // 如果LSAN正在运行，则不处理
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
    
    struct process_info *process_i = target_processes.lookup(&pid_key);
    if (!process_i || process_i->lsan_running == LSAN_RUNNING) {
        return 0; // 如果LSAN正在运行，则不处理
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
    data.alloc_site = (void*) PT_REGS_IP(ctx); // 保存分配点的地址

    if (data.size % 4096 == 0) {
        return 0; // 忽略大于4096字节的分配，因为大概率就是缓冲区分配或者其它系统的分配
    }

    alloc_events.update(&key, &data);
    mem_in_use.update((u64*) &addr, &data); // 更新内存使用情况
    
    // 延迟检测机制：每N次分配才触发一次LSAN检测
    u32 *counter = alloc_counter.lookup(&pid_key);
    u32 count = counter ? (*counter + 1) : 1;
    alloc_counter.update(&pid_key, &count);
    
    // 每100次分配触发一次检测
    if (count % CHECK_FREQUENCY == 0) {
        int ret = bpf_send_signal(LSAN_DETECTION_SIGNAL);
        if (ret < 0) {
            bpf_trace_printk("Failed to send LSAN signal to PID: %d, error: %d\n", pid, ret);
        } else {
            bpf_trace_printk("LSAN signal sent to PID: %d successfully (count: %d)\n", pid, count);
        }
    }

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

    struct process_info *process_i = target_processes.lookup(&pid_key);
    if (!process_i || process_i->lsan_running == LSAN_RUNNING) {
        return 0; // 如果LSAN正在运行，则不处理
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
    
    struct process_info *process_i = target_processes.lookup(&pid_key);
    if (!process_i || process_i->lsan_running == LSAN_RUNNING) {
        return 0; // 如果LSAN正在运行，则不处理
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
    data.alloc_site = (void*) PT_REGS_IP(ctx); // 保存分配点的地址

    if (data.size % 4096 == 0) {
        return 0; // 忽略大于4096字节的分配，因为大概率就是缓冲区分配或者其它系统的分配
    }

    // 如果整个内存块被重新分配地址，需要删除mem_in_use中的旧管理结构，因为free_enter不会捕获realloc内部的free
    if (data.prev_ptr != data.addr) {
        mem_in_use.delete((u64*) &data.prev_ptr);
    }

    alloc_events.update(&key, &data);
    mem_in_use.update((u64*) &addr, &data); // 更新内存使用情况
    
    // 延迟检测机制：每N次分配才触发一次LSAN检测
    u32 *counter = alloc_counter.lookup(&pid_key);
    u32 count = counter ? (*counter + 1) : 1;
    alloc_counter.update(&pid_key, &count);
    
    // 每100次分配触发一次检测
    if (count % CHECK_FREQUENCY == 0) {
        int ret = bpf_send_signal(LSAN_DETECTION_SIGNAL);
        if (ret < 0) {
            bpf_trace_printk("Failed to send LSAN signal to PID: %d, error: %d\n", pid, ret);
        } else {
            bpf_trace_printk("LSAN signal sent to PID: %d successfully (count: %d)\n", pid, count);
        }
    }

    return 0;
}

int free_enter(struct pt_regs *ctx) {
    // Check if the current process is in the target list
    u64 pid_tgid = bpf_get_current_pid_tgid();
    u32 pid = pid_tgid >> 32;
    u64 pid_key = (u64) pid;
    if (pid == 0 || !target_processes.lookup((u64*) &pid_key)) {
        return 0; // Skip if the current process is not a target
    }

    struct process_info *process_i = target_processes.lookup(&pid_key);
    if (!process_i || process_i->lsan_running == LSAN_RUNNING) {
        return 0; // 如果LSAN正在运行，则不处理
    }

    struct data_t data = {};

    unsigned long addr = PT_REGS_PARM1(ctx);
    bpf_get_current_comm(&data.comm, sizeof(data.comm));
    u64 timestamp = bpf_ktime_get_ns();
    u64 key = timestamp << 32 | pid;

    // catch the current process ID and name
    data.pid = pid;
    data.alloc_type = FREE;
    data.addr = (void*) addr;
    data.timestamp = timestamp;

    alloc_events.update(&key, &data);
    mem_in_use.delete((u64*) &addr); // 删除内存使用情况

    // 将释放的地址存入latest_alloc中，供munmap_exit使用
    struct alloc_ctx free_ctx = {
        .prev_ptr = (void*)addr,  // 存储要释放的地址
        .size = 0,                // free不需要size
        .timestamp = timestamp
    };

    latest_alloc.update(&pid_tgid, &free_ctx);
    return 0;
}

// munmap 退出探针 - 用于检测实际的内存释放
int munmap_exit(struct pt_regs *ctx) {
    u64 pid_tgid = bpf_get_current_pid_tgid();
    u32 pid = pid_tgid >> 32;
    
    u64 pid_key = (u64) pid;
    // 只处理目标进程
    if (pid == 0 || !target_processes.lookup((u64*) &pid_key)) {
        return 0;
    }
    
    struct process_info *process_i = target_processes.lookup(&pid_key);
    if (!process_i || process_i->lsan_running == LSAN_RUNNING) {
        return 0; // 如果LSAN正在运行，则不处理
    }

    // 查找free_enter存储的上下文
    struct alloc_ctx *free_ctx = latest_alloc.lookup(&pid_tgid);
    if (!free_ctx) {
        return 0; // 未找到free上下文，可能不是由free触发的munmap
    }
    
    // 获取munmap的地址参数（第一个参数）
    unsigned long munmap_addr = PT_REGS_PARM1(ctx);
    
    // 比对地址是否相同
    if ((void*)munmap_addr != free_ctx->prev_ptr) {
        return 0; // 地址不匹配，不是我们关心的munmap
    }
    
    // 地址匹配，执行延迟检测机制
    u32 *counter = alloc_counter.lookup(&pid_key);
    u32 count = counter ? (*counter + 1) : 1;
    alloc_counter.update(&pid_key, &count);
    
    // 每100次分配触发一次检测
    if (count % CHECK_FREQUENCY == 0) {
        int ret = bpf_send_signal(LSAN_DETECTION_SIGNAL);
        if (ret < 0) {
            bpf_trace_printk("Failed to send LSAN signal to PID: %d, error: %d\n", pid, ret);
        } else {
            bpf_trace_printk("LSAN signal sent to PID: %d successfully (count: %d)\n", pid, count);
        }
    }
    
    // 清理latest_alloc中的记录
    latest_alloc.delete(&pid_tgid);
    
    return 0;
}