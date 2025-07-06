#include <linux/bpf.h>
#include <linux/ptrace.h>
#include <linux/types.h>
#include <linux/sched.h>

struct data_t {
    u32 pid;            // Process ID
    char comm[64];      // Process name
    gfp_t gfp_flags;    // GFP flags
    u64 size;           // Size of the allocation
    u64 timestamp;      // Timestamp of the event
    void* addr;     // Address of the allocated memory
} alloc_data_t;

BPF_STACK_TRACE(stack_traces, 1024);
BPF_HASH(alloc_events, u64, struct data_t, 1024);

// Function to handle allocation events
// including: kmalloc, kmem_cache_alloc
int kalloc_ret(struct pt_regs *ctx) {
    struct data_t data = {};

    size_t size = PT_REGS_PARM1(ctx);
    gfp_t gfp_flags = PT_REGS_PARM2(ctx);
    u32 pid = bpf_get_current_pid_tgid() >> 32;
    bpf_get_current_comm(&data.comm, sizeof(data.comm));
    unsigned long addr = PT_REGS_RC(ctx);
    u64 timestamp = bpf_ktime_get_ns();
    u64 key = timestamp << 32 | pid;

    // catch the current process ID and name
    data.pid = pid,
    data.gfp_flags = gfp_flags,
    data.size = size,
    data.timestamp = timestamp,
    data.addr = (void*) addr,

    alloc_events.update(&key, &data);

    return 0;
}

// Function to handle free events
// including: kfree, __free_pages, vfree
int free_enter(struct pt_regs *ctx) {
    struct data_t data = {};

    unsigned long addr = PT_REGS_PARM1(ctx);
    u32 pid = bpf_get_current_pid_tgid() >> 32;
    bpf_get_current_comm(&data.comm, sizeof(data.comm));
    u64 timestamp = bpf_ktime_get_ns();
    u64 key = timestamp << 32 | pid;

    // catch the current process ID and name
    data.pid = pid,
    data.addr = (void*) addr,
    data.timestamp = timestamp,

    alloc_events.update(&key, &data);

    return 0;
}

// Function to handle page allocation events
int alloc_pages_ret(struct pt_regs *ctx) {
    struct data_t data = {};

    gfp_t gfp_flags = PT_REGS_PARM1(ctx);
    size_t order = PT_REGS_PARM2(ctx);
    u32 pid = bpf_get_current_pid_tgid() >> 32;
    bpf_get_current_comm(&data.comm, sizeof(data.comm));
    unsigned long addr = PT_REGS_RC(ctx);
    u64 size = (1UL << order) * PAGE_SIZE; // Calculate size from order
    u64 timestamp = bpf_ktime_get_ns();
    u64 key = timestamp << 32 | pid;

    // catch the current process ID and name
    data.pid = pid,
    data.gfp_flags = gfp_flags,
    data.size = size,
    data.timestamp = timestamp,
    data.addr = (void*) addr,

    alloc_events.update(&key, &data);

    return 0;
}

// Function to handle vmalloc events
int vmalloc_ret(struct pt_regs *ctx) {
    struct data_t data = {};

    size_t size = PT_REGS_PARM1(ctx);
    u32 pid = bpf_get_current_pid_tgid() >> 32;
    bpf_get_current_comm(&data.comm, sizeof(data.comm));
    unsigned long addr = PT_REGS_RC(ctx);
    u64 timestamp = bpf_ktime_get_ns();
    u64 key = timestamp << 32 | pid;

    // catch the current process ID and name
    data.pid = pid,
    data.size = size,
    data.timestamp = timestamp,
    data.addr = (void*) addr,

    alloc_events.update(&key, &data);

    return 0;
}