# MIAYC System Sampler开发文档

## 1. 总体介绍

MIAYC System Sampler是MIAYC项目的内存采样部分，，为整个项目提供了以下功能：
1. **系统内存分配实时采样**。
2. **机器学习数据分析**。

### 整体框架
![MIAYC System Sampler整体框架](../img/system/SamplerFramework.png)

## 2. 工作流程
Sampler采用了**eBPF**技术对系统内存进行采样和分析。

### sampler.py
`sampler.py`是整个采样器的主程序，充当eBPF程序的**用户态程序**，对采样数据进行整合，并采用**机器学习算法**在目标程序运行时进行内存泄漏分析。

`sampler.py`采用**多线程**编程，将两个重要的功能分为两个线程并发执行：
* `polling_target`: 负责不断**轮询内核态部分中的`target_processes`**列表，如果有新进程添加到列表中，则在控制台打印通知用户
* `trace_alloc_events`: 负责追踪并**使用机器学习算法在目标程序运行时对数据进行分析**。

主函数如下：

```python
if __name__ == "__main__":
    # ensure BPF filesystem is mounted and create/pin the map
    mount_bpf_filesystem()

    bpf = BPF(src_file="sampler.bpf.c")

    create_and_pin_map(bpf)

    # 获取默认 libc 路径
    libc_path = find_libc_path()
    
    # attach probes for alloc and free function
    if libc_path:
        print(f"Using libc at: {libc_path}")
        try:
            # 附加 malloc uprobe
            bpf.attach_uprobe(name=libc_path, sym="malloc", fn_name="malloc_entry")
            # 附加 malloc uretprobe
            bpf.attach_uretprobe(name=libc_path, sym="malloc", fn_name="malloc_ret")
            # 附加 free uprobe
            bpf.attach_uprobe(name=libc_path, sym="free", fn_name="free_enter")
        except Exception as e:
            print(f"Error attaching probes: {e}")
            sys.exit(1)
    else:
        print("Failed to find libc library. Exiting.")
        sys.exit(1)

    # create threads for polling and tracing
    t1 = threading.Thread(target=polling_target, args=(bpf,))
    t2 = threading.Thread(target=trace_alloc_events, args=(bpf,))

    try:
        # start the threads
        t1.start()
        t2.start()
        # t3.start()

        while not stop_signal.is_set():
            time.sleep(1)

    except KeyboardInterrupt:
        # set the stop signal to terminate the threads
        stop_signal.set()
        print("Stopping tracing...")

    # wait for the threads to finish
    t1.join()
    t2.join()

    if os.path.exists("/sys/fs/bpf/target_processes"):
        os.remove("/sys/fs/bpf/target_processes")
        print("Removed pinned map /sys/fs/bpf/target_processes")

    print("Tracing terminated.")
```

主程序会首先完成BPF内存的挂载，然后创建两个子线程开始执行程序的核心逻辑。

我们还另外创建了两个特殊对象：

```python
# stop signal for threads
stop_signal = threading.Event()
# lock for bpf
bpf_lock = threading.Lock()
```
* `stop_signal`: 全局停止信号，任何一个线程出现`Exception/KeyboardInterrupt`都会设置信号，使其它线程随之终止。
* `bpf_lock`: 由于多个线程都会对`bpf`对象的某一部分进行操作，为防止**竞态条件**发生，任何对`bpf`操作的临界区都会带上互斥锁。

#### mount_bpf_filesystem
负责将bpf内存空间**以文件形式挂载到fs**中。

```python
def mount_bpf_filesystem():
    """确保 BPF 文件系统已挂载"""
    mount_point = "/sys/fs/bpf"
    if not os.path.exists(mount_point):
        os.makedirs(mount_point, exist_ok=True)
    
    # 检查是否已挂载
    if not os.path.ismount(mount_point):
        os.system(f"sudo mount -t bpf bpf {mount_point}")
```

#### create_and_pin_map
负责将`target_processes`内存段挂载到文件系统中，方便目标程序**与eBPF监控程序通信**。

```python
def create_and_pin_map(bpf):
    """创建并固定 target_processes map"""
    map_path = "/sys/fs/bpf/target_processes"
    
    # 如果 map 已存在，直接返回
    if os.path.exists(map_path):
        print(f"Map already exists at {map_path}")
        return
    
    # 获取 map 的文件描述符
    try:
        # 从 BCC 获取 map 对象
        target_map = bpf["target_processes"]
        map_fd = target_map.map_fd
        
        # 固定 map 到文件系统
        ret = bcc.lib.bpf_obj_pin(map_fd, map_path.encode())
        if ret != 0:
            raise RuntimeError(f"Failed to pin map: {ctypes.get_errno()}")
        
        print(f"Successfully pinned map at {map_path}")
        
        # 设置权限
        os.chmod(map_path, 0o666)
        
    except Exception as e:
        print(f"Error creating/pinning map: {str(e)}")
        # 回退到使用 bpftool
        os.system("sudo bpftool map create /sys/fs/bpf/target_processes " +
                  "type hash key 8 value 4 entries 64 name target_processes")
        os.system("sudo chmod 666 /sys/fs/bpf/target_processes")
```

#### polling_target
轮询`target_processes`哈希表，向控制台输出通知添加的新进程。

```python
# polling the fifo to manage target processes:
def polling_target(bpf):
    try:
        new_added_list = []
        while not stop_signal.is_set():
            # ...
            # print new added processes

            time.sleep(1)  # sleep for 1s before polling again

    except Exception as e:
        print(f"Error in polling_fifo: {e}")
        stop_signal.set()

    exit(0)
```

#### trace_alloc_events
`trace_alloc_events`负责追踪并**使用机器学习算法在目标程序运行时对数据进行分析**。

```python
# trace the allocation events
def trace_alloc_events(bpf):
    # ...

    try:
        print("Start tracing and analyzing allocation events...\n")
        # ...

        # main loop, print the tracing info and analyze the allocation events
        while not stop_signal.is_set():
            # ...
            # machine learning analysis, maybe another new thread

        # store the allocation events and the analysis results in a file
        print("Stop tracing! Collecting data...\n")
        # ...
        # save trace info to log file

        print(f"Data collected and saved to {filename}\n")

    except Exception as e:
        print(f"Error: {e}")
        exit(0)

    exit(0)
```

### sampler.bpf.c
`sampler.bpf.c`是采样器的**eBPF字节码程序**，是位于内核空间上的一段程序，定义了**探针函数**以对指定的内存分配函数进行采样。
当目标程序调用内存分配函数(例如`malloc`和`free`)时，程序中定义的**uprobe**探针就会被触发执行后续逻辑。

#### 主要数据结构

```c
struct data_t {
    enum type {
        MALLOC,       // kmem_cache_alloc
        FREE,        // kfree    
        OTHER,                  // Other types of allocations
    } alloc_type;               // Type of allocation

    u32 pid;                    // Process ID
    char comm[64];              // Process name
    u64 size;                   // Size of the allocation
    u64 timestamp;              // Timestamp of the event
    void* addr;                 // Address of the allocated memory
} alloc_data_t;

BPF_HASH(alloc_events, u64, struct data_t, 1024);
BPF_HASH(target_processes, u64, u32, 64);                   // pid of the target process
```

* `struct data_t`: 需要采样的数据
* `alloc_events`: 以`timestamp << 32 | pid`为键(确保能够区分每一次函数调用)，`struct data_t`为值的Map，存储所有采样数据。
* `target_processes`: 存储目标进程`pid`。为了简化程序开发，避免不必要的复杂性，`pid`同时作为键和值。

以下是程序中定义的**uprobe**探针：
#### malloc
用户态函数在返回时，**存储第一个参数的寄存器会被设置为返回值**，由于uprobe探测器的局限性，单纯使用uretprobe监控`malloc`的返回事件**无法获取第一个参数**，也就是`size`。

为了能够同时获得`size`和分配地址`addr`，我们要将两个字段分开为uprobe和uretprobe两个探测器获取。

##### malloc_entry
`malloc_entry`负责监控`malloc`函数的入口，获取`malloc`的`size`参数。

```c
// malloc 入口探针
int malloc_entry(struct pt_regs *ctx, size_t size) {
    // 获取线程ID (PID+TID)
    u64 pid_tgid = bpf_get_current_pid_tgid();
    
    u64 pid_key = (u64) pid;
    // 只处理目标进程
    if (pid == 0 || !target_processes.lookup((u64*) &pid_key)) {
        return 0;
    }
    
    // 存储上下文
    struct malloc_ctx ctx_data = {
        .size = size,
        .timestamp = bpf_ktime_get_ns()
    };
    
    current_malloc.update(&pid_tgid, &ctx_data);
    return 0;
}
```

为了能够**让同一次用户态函数调用的采样数据在uprobe和uretprobe**之间传递，我们定义了如下内存段：

```c
// 定义存储上下文的结构
struct malloc_ctx {
    size_t size;        // 存储 malloc 的 size 参数
    u64 timestamp;      // 入口时间戳
};

BPF_HASH(current_malloc, u64, struct malloc_ctx, 1024);    
```

`struct malloc_ctx`定义了一个**存储上下文的结构**，函数调用时间以**函数入口为准**，同时我们存储从`malloc_entry`获取的原始`size`参数。

由于通过寄存器上下文来断定是哪一次函数调用太过困难，我们直接定义了内存段`current_malloc`，以`pid_tgid`为键，用于记录**每一个线程最后一个`malloc`的上下文**，这样当`malloc_entry`执行结束时，未来的某个时候`malloc_ret`被触发采样这次函数调用时，通过`pid_tgid`查询`malloc_ctx`，必定能找到这个线程尚未采样完数据的`malloc`调用。

同时，我们对0号进程和**不相关进程**进行过滤，避免了不必要的开销。

##### malloc_ret
`malloc_ret`负责在`malloc`返回时获取剩下的数据。

```c
int malloc_ret(struct pt_regs *ctx) {
    u64 pid_tgid = bpf_get_current_pid_tgid();
    u32 pid = pid_tgid >> 32;
    
    u64 pid_key = (u64) pid;
    // 只处理目标进程
    if (pid == 0 || !target_processes.lookup((u64*) &pid_key)) {
        return 0;
    }
    
    // 查找存储的上下文
    struct malloc_ctx *ctx_data = current_malloc.lookup(&pid_tgid);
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
```

`malloc_ret`会根据`pid_tgid`查到找最后未处理完的`malloc`，构造`data_t`并添加到`alloc_events`中。

#### free
`free_enter`负责监控`free`函数的入口并更新事件数据结构。

```c
int malloc_ret(struct pt_regs *ctx) {
    u64 pid_tgid = bpf_get_current_pid_tgid();
    u32 pid = pid_tgid >> 32;
    
    u64 pid_key = (u64) pid;
    // 只处理目标进程
    if (pid == 0 || !target_processes.lookup((u64*) &pid_key)) {
        return 0;
    }
    
    // 查找存储的上下文
    struct malloc_ctx *ctx_data = current_malloc.lookup(&pid_tgid);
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
```

### sampler.hpp
`sampler.hpp`是提供给目标程序**与采样器通信的工具库**。

主要功能包括：
* **设置本程序为采样器目标程序**
* **当采样器检测到内存问题时，向目标程序发出信号**
* **出现内存问题后执行一系列操作**

#### 设置目标程序
这部分由`set_target_process`负责。

```cpp
int set_target_process() {
    int map_fd = bpf_obj_get("/sys/fs/bpf/target_processes");
    if (map_fd < 0) {
        std::cerr << "Failed to open target_processes map: " << strerror(errno);
        return 1; 
    }

    int pid = getpid(); // Get the current process ID
    uint64_t pid_key = static_cast<uint64_t>(pid);
    bpf_map_update_elem(map_fd, &pid_key, &pid, BPF_ANY);

    std::cout << "Target process set successfully: PID = " << pid << std::endl;

    return 0;
}
```

程序逻辑比较简单：打开[由采样器挂载好的`target_processes`](#mount_bpf_filesystem)，调用bpf库函数直接更新`target_processes`段。

#### 接收采样器信号

#### 执行内存问题处理操作