# MIAYC System Sampler开发文档

## 1. 总体介绍

MIAYC System Sampler是MIAYC项目的内存采样部分，，为整个项目提供了以下功能：
1. **系统内存分配实时采样**。
2. **机器学习数据分析**。

### 整体框架
![](../image/system/SamplerFramework.png)

## 2. 工作架构
### 目标程序
目标程序分为**注入代码**和**普通代码**两部分，其中**注入代码**负责与采样器通信，**普通代码**为目标程序的正常逻辑。

`inject_code.py`负责将注入代码插入到目标程序中，注入代码主要包括：
1. 引入`sampler.h`头文件，并在程序主函数最开头插入`INJECTED_CODE`宏。
2. 将所有`free`替换为**自定义的随机释放操作**，制造内存泄漏。

#### INJECTED_CODE宏
宏代码如下：
```c
#define INJECTED_CODE   /* Set the current process as the target process for sampling */ \
                        if (set_target_process() != 0) {    \
                            fprintf(stderr, "MIAYC Sampler: Failed to set the target process.\n");  \
                        } else { \
                            printf("MIAYC Sampler: Successfully initialized for PID %d\n", getpid()); \
                        } \
                        /* Set up LSAN signal handler and environment */ \
                        setup_lsan_signal_handler(); \
                        printf("MIAYC Sampler: Initializing monitoring for PID %d\n", getpid()); \
                        /* srand for randomly triggering free() */ \
                        srand((unsigned int)time(NULL) ^ getpid()); \
                        /* create lsan check thread*/   \
                        printf("AUTO_CHECK=%s\n", getenv("AUTO_CHECK")); \
                        if (getenv("AUTO_CHECK") && strcmp(getenv("AUTO_CHECK"), "1") == 0) {   \
                            auto_lsan_check();  \
                        }
```

我们还为**动态库预加载技术**定义了`__attribute__((constructor))`函数，方便直接设置`LD_PRELOAD`在加载时运行初始化代码：
```c
/** preload code for sampler.so */
void init_component() {
    /* Set the current process as the target process for sampling */ 
    if (set_target_process() != 0) {    
        fprintf(stderr, "MIAYC Sampler: Failed to set the target process.\n");  
    } else { 
        printf("MIAYC Sampler: Successfully initialized for PID %d\n", getpid()); 
    } 
    /* Set up LSAN signal handler and environment */ 
    setup_lsan_signal_handler(); 
    printf("MIAYC Sampler: Initializing monitoring for PID %d\n", getpid()); 
    /* srand for randomly triggering free() */ 
    srand((unsigned int)time(NULL) ^ getpid()); 
    /* create lsan check thread*/   
    printf("AUTO_CHECK=%s\n", getenv("AUTO_CHECK")); 
    if (getenv("AUTO_CHECK") && strcmp(getenv("AUTO_CHECK"), "1") == 0) {   
        auto_lsan_check();  
    }
}
```

##### `set_target_process`
`set_target_process`负责将当前进程的`pid`添加到采样器的目标进程列表中，供采样器识别。

`sampler.py`事先将`target_processes`内存段挂载到文件系统中:
```python
def create_and_pin_map(bpf):
    """创建并固定 target_processes map"""
    map_path = "/sys/fs/bpf/target_processes"
    
    # ... existing code ...
    # 从 BCC 获取 map 对象
    target_map = bpf["target_processes"]
    map_fd = target_map.map_fd
    
    # 固定 map 到文件系统
    ret = bcc.lib.bpf_obj_pin(map_fd, map_path.encode())
    # ...existing code ...    
```

`set_target_process`通过bpf库函数直接更新该内存段：
```c
int set_target_process(void) {
    /* ...existing code*/
    
    int map_fd = bpf_obj_get("/sys/fs/bpf/target_processes");
    /* ...existing code*/
    struct process_info process_i = {
        .pid = (u64) pid,
        .start_timestamp = start_timestamp,
        .is_end = 0  /* 初始化为未结束状态 */
    };
    
    /* Copy process name to the comm field */
    strncpy(process_i.comm, comm, sizeof(process_i.comm) - 1);
    process_i.comm[sizeof(process_i.comm) - 1] = '\0'; /* Ensure null termination */

    int result = bpf_map_update_elem(map_fd, &pid_key, &process_i, BPF_ANY);
    /* ...existing code*/
}
```

##### `setup_lsan_signal_handler`
`setup_lsan_signal_handler`负责设置**LSAN信号处理函数**，当sampler向目标程序发送`SIGRTMIN + 1`(LSAN_CHECK_SIGNAL)信号时，目标程序会调用`__lsan_do_recoverable_leak_check`函数进行内存泄漏检测。

```c
/* 设置LSAN信号处理 */
void setup_lsan_signal_handler(void) {
    struct sigaction sa;
    memset(&sa, 0, sizeof(sa));
    
    sa.sa_sigaction = lsan_signal_handler;
    sa.sa_flags = SA_SIGINFO | SA_RESTART;
    sigemptyset(&sa.sa_mask);
    /* 在信号处理期间屏蔽LSAN检测信号，防止递归调用 */
    sigaddset(&sa.sa_mask, LSAN_DETECTION_SIGNAL);
    
    /* 保存旧信号集，在handler运行期间使用sa_mask规定的新信号集 */
    if (sigaction(LSAN_DETECTION_SIGNAL, &sa, &old_sigaction) == -1) {
        perror("sigaction");
        fprintf(stderr, "Failed to setup LSAN signal handler\n");
    } else {
        printf("LSAN signal handler setup successfully for PID %d\n", getpid());
    }
}
```
其中，我们调用`sigaddset`函数**在信号处理期间屏蔽LSAN检测信号**，防止递归调用。

`lsan_signal_handler`为实际的信号处理函数：
```c
/* LSAN信号处理函数 */
void lsan_signal_handler(int sig, siginfo_t *info, void *context) {
    if (sig == LSAN_DETECTION_SIGNAL) {
        /* 防止重入 */
        if (lsan_running) {
            return;
        }
        lsan_running = 1;
        /* 注意：LSAN_RUNNING状态已在BPF端设置，这里不再重复设置 */
        
        /* 执行LSAN检测 */
        perform_lsan_detection();
        
        lsan_running = 0;
        set_process_lsan_running(LSAN_IDLE);    /* 检测完成后重新启用ebpf检测 */
    }
}
```
`lsan_running`是一个**原子性**的标志变量，在**接收端**防止信号处理函数重入。
同时，我们向映射的`lsan_running_state`内存段写入当前状态，供采样器识别，在**发送端**防止重复发送信号。

本handler作为一个可用检测方案。

##### `srand`
`srand`负责为后续的**随机释放**操作设置随机数种子。

##### `auto_lsan_check`
`auto_lsan_check`负责创建一个**后台线程**，该线程会每隔`LSAN_CHECK_CIRCLE`主动调用`__lsan_do_recoverable_leak_check`函数进行内存泄漏检测。

```c
void auto_lsan_check(void) {
    pid_t pid = getpid(); /* 获取当前进程ID */

    /* create the thread */
    if (pthread_create(&lsan_check_thread_tid, NULL, (void *(*)(void *))loop_lsan_check, NULL) != 0) {
        fprintf(stderr, "Failed to create LSAN check thread for PID %d: %s\n", pid, strerror(errno));
    } else {
        printf("LSAN check thread created successfully for PID %d\n", pid);
    }
    pthread_detach(lsan_check_thread_tid); /* 分离线程，避免资源泄漏 */
}
```
`auto_lsan_check`通过`pthread_create`创建一个新线程，线程函数为`loop_lsan_check`。并设置thread为**分离状态**，避免资源泄漏，在主程序退出时该线程资源自动被回收。

```c
void loop_lsan_check(u64 start_timestamp) {
    u64 current_epoch = 0;

    while (1) {
        u64 current_timestamp = get_monotonic_ns();
        if ((current_timestamp - start_timestamp) / CHECK_CIRCLE > current_epoch) {
            /* 触发LSAN检测信号 */
            perform_lsan_detection();
            current_epoch = (current_timestamp - start_timestamp) / CHECK_CIRCLE;
        }
    }
}
```
'loop_lsan_check`是线程的实际执行函数，函数会**每隔`LSAN_CHECK_CIRCLE`纳秒调用一次`perform_lsan_detection`**。

通过给[`run_test.py`](../system/test/run_test.py)传递参数`--auto-check`，设置环境变量`AUTO_CHECK=1`，可以启用该功能(模型训练用)：
```python
# ../system/test/run_test.py

# Set AUTO_CHECK env for all test cases
env = os.environ.copy()
if args.auto_check:
    env["AUTO_CHECK"] = "1"
else:
    env["AUTO_CHECK"] = "0"

with open(log_file, "w") as f:
    result = subprocess.run(
        run_cmd,
        stdout=f,
        stderr=f,
        cwd=os.path.dirname(executable),
        env=env
    )
```

#### 随机释放
`free`被替换为`random_free`，该函数会根据随机数决定是否释放内存。
```python
# ../system/test/change/inject_code.py

# ... existing code ...
    n = 64
    replacement = f'''/* RANDOM FREE INJECTION START */ if (!(rand() % {n} == 0)) free({freed_var}); /* RANDOM FREE INJECTION END */'''
# ... existing code ...
```

`n`是一个释放因子。`n`愈大，**泄漏的概率越小**。`n`可以自由调整。
随机释放功能可以通过给[`run_test.py`](../system/test/run_test.py)传递参数`--random-free`来插入代码。

### eBPF内核态
`sampler.bpf.c`是eBPF的内核态部分，负责**内存分配采样**，并向**eBPF用户态**发送原始采样数据。

#### 数据结构和内存段
```c
// 记录分配事件的数据结构
struct data_t {
    enum type {
        MALLOC,                 // malloc
        CALLOC,                 // calloc
        REALLOC,                // realloc
        FREE,                   // kfree    
        OTHER,                  // Other types of allocations
    } alloc_type;               // Type of allocation

    u32 pid;                    // 进程ID
    u64 size;                   // 分配事件内存大小(alloc事件为本次内存分配大小，free事件为本次释放内存大小)
    u64 timestamp;              // 时间戳
    u64 prev_timestamp;         // (realloc和free事件专用) 上一次分配事件的时间戳
    void* addr;                 // 当前事件分配的内存地址
    void* alloc_site;           // 分配站点
    void* prev_ptr;             // (realloc和free事件专用) 上一次分配事件的内存地址
} alloc_data_t;

// 记录目标进程的数据结构
struct process_info {
    u64 pid;                    // 进程ID   
    u64 start_timestamp;        // 进程启动时间戳
    char comm[256];             // 进程名称
    int is_end;                 // 进程是否结束，0: 运行中, 1: 已结束
};

// 记录LSAN检测结果的数据结构，用于传递给用户态生成分类模型label
struct lsan_result {
    u32 pid;                    // 进程ID
    u32 processed;              // 结果是否已处理 0: 未处理, 1: 已处理，针对eBPF用户态程序的轮询操作设计，防止重复处理
    u64 leak_bytes;             // 检测到的泄漏字节数
    long lsan_check_epoch;      // LSAN检查发生的epoch，由sampler.h计算出来。
};

BPF_PERF_OUTPUT(alloc_events);                                                  // 存储分配事件，以时间戳和 pid 组合为 key
BPF_HASH(target_processes, u64, struct process_info, 512);                      // pid of the target process, pid as key
BPF_HASH(lsan_output, u64, struct lsan_result, 8192);                           // LSAN检测结果，以 pid 为 key
```

#### 采样探针
`sampler.bpf.c`采用**uprobe和kprobe**技术，对`libc`的内存分配函数进行采样，包括`malloc`、`calloc`、`realloc`和`free`。

以`malloc`为例，采样探针主要逻辑如下：
```c
// malloc 入口探针
int malloc_entry(struct pt_regs *ctx, size_t size) {
    // ...existing code...
    // 只处理目标进程
    if (pid == 0 || !target_processes.lookup((u64*) &pid_key)) {
        return 0;
    }

    // 检查LSAN运行状态
    if (current_lsan_state == LSAN_RUNNING) {
        return 0; // 如果LSAN正在运行，则不处理
    }

    // 创建储上下文
    struct alloc_ctx ctx_data = {
        .size = size,
        .timestamp = bpf_ktime_get_ns()
    };

    latest_alloc.update(&pid_tgid, &ctx_data);  // 向最新分配上下文中写入数据，供malloc_ret读取
    return 0;
}

// malloc_ret's return probe to collect data
int malloc_ret(struct pt_regs *ctx) {
    // ...existing code...
    // 过滤无关进程和检查LSAN运行状态，同entry
    // 查找存储的上下文
    struct alloc_ctx *ctx_data = latest_alloc.lookup(&pid_tgid);
    if (!ctx_data) {
        return 0; // 未找到上下文
    }
    
    struct data_t data = {};
    unsigned long addr = PT_REGS_RC(ctx);
    u64 timestamp = ctx_data->timestamp;
    u64 key = timestamp << 32 | pid;

    // 更新data结构体
    // ...existing code...

    if (data.size % 4096 == 0) {
        return 0; // 忽略大于4096字节的分配，因为大概率就是缓冲区分配或者其它系统的分配
    }

    alloc_events.perf_submit(ctx, &data, sizeof(data)); // 向perf缓冲区提交数据
    
    return 0;
}
```
由于**第一个参数的寄存器值在函数返回点可能发生变化**，我们需要在入口探针中**保存上下文（存储addr值）**，以便在返回探针中使用。

此外，为了能够设置`process_info`的`is_end`标志位，我们需要`exit()`系统调用的返回点设置探针：
```c    
int exit_exit(struct pt_regs *ctx) {
    // ...existing code...

    // 查找并标记进程已结束，但不删除进程信息（保留用于后续处理）
    struct process_info *proc_info = target_processes.lookup((u64*) &pid_key);
    if (proc_info) {
        proc_info->is_end = 1;                          // 标记进程已结束
        target_processes.update(&pid_key, proc_info);   // 更新进程信息
    }
   
    return 0;
}
```

### eBPF用户态采样器
eBPF用户态部分的**主程序**位于`sampler.py`中，负责以下功能：
1. **加载eBPF程序**。进行bpf系统挂载、获取动态库路径、创建BPF对象并附加探针等初始化操作。
2. **处理采样数据**。从perf缓冲区读取采样数据并保存。

#### 加载eBPF程序
`sampler.py`使用`bcc`库加载eBPF程序，并附加探针：

```python
    # 挂载载BPF文件系统
    mount_bpf_filesystem()

    bpf = BPF(src_file="sampler.bpf.c")

    # 将BPF Map固定到bpf文件系统
    create_and_pin_map(bpf)
    create_and_pin_lsan_map(bpf)
    create_and_pin_lsan_running_state_map(bpf)

    # 查找动态链接库
    lsan_path = find_liblsan_path()
    libc_path = find_libc_path()
    
    # 确定使用哪个库和符号
    # ...existing code...
    
    # 附加探针
    # attach malloc uprobe
    bpf.attach_uprobe(name=target_lib, sym=malloc_sym, fn_name="malloc_entry")
    # attach malloc uretprobe
    bpf.attach_uretprobe(name=target_lib, sym=malloc_sym, fn_name="malloc_ret")
    # ...other probes...
```

#### 处理采样数据
`sampler.py`采用了**多线程编程**，与用户态采样器有关的线程如下：
1. `polling_target`: 轮询`target_processes`内存段，获取目标进程列表。
2. `polling_lsan_output_map`: 轮询`lsan_output`内存段，获取LSAN检测结果。
3. `perf_buffer_poll_thread`: 轮询perf缓冲区，获取struct data_t采样数据。

##### 重要数据结构
```python
lsan_results = {}           # 存储LSAN检测结果，pid -> epoch -> LSANResult对象
processes = {}              # 存储目标进程信息，pid -> {start_timestamp, comm, current_epoch, ended}
raw_alloc_events = []       # 存储原始分配事件数据的临时列表
```

##### `polling_target`
```python
def polling_target(bpf):
    new_added_list = []
    while not stop_signal.is_set():
        # 保存Map快照，防止长时间持有锁
        with bpf_general_lock:
            target_processes = bpf.get_table("target_processes")
            snapshot = list(target_processes.items())

        # 遍历获取新进程信息
        for pid_key, process_i in snapshot:
            pid_val = pid_key.value
            added = False
            with processes_lock:
                if pid_val not in processes:
                    processes[pid_val] = {
                        'start_timestamp': process_i.start_timestamp,
                        'comm': process_i.comm.decode('utf-8', errors='ignore'),
                        'current_epoch': 0,
                        'ended': False,
                    }
                    new_added_list.append(pid_val)
                    added = True
                if process_i.is_end == 1 and pid_val in processes:
                    processes[pid_val]['ended'] = True
            if added:
                logging.info(f"New target process added: PID = {pid_val}")
                print(f"New target process added: PID = {pid_val}")

        time.sleep(0.01)
```

##### `polling_lsan_output_map`
```python
def polling_lsan_output_map(bpf):
    """轮询LSAN输出BPF map，解析泄漏信息"""
    while not stop_signal.is_set():
        # 获取lsan_output map
        with bpf_general_lock:
            lsan_map = bpf["lsan_output"]
            
            # 遍历BPF map中的所有条目
            for key, result in lsan_map.items():
                # 检查是否已处理
                if result.processed == 0:  # 未处理
                    LSANResult(key, result)
                    
                    # 标记为已处理
                    result.processed = 1
                    lsan_map[key] = result

        time.sleep(0)  # 避免过于频繁的轮询
```

其中`LSANResult`类结构如下：
```python
class LSANResult:
    def __init__(self, key, result):
        self.pid = result.pid  # 进程ID
        self.timestamp = key.value  # 时间戳
        self.raw_leak_bytes = result.leak_bytes  # 原始泄漏字节数
        self.lsan_check_epoch = result.lsan_check_epoch  # LSAN检查ID
        self.leak_bytes = None

        if self.pid not in lsan_results:
            lsan_results[self.pid] = {}

        # 当发送信号时必然已经是下一个epoch，所以该次检测的epoch是当前epoch - 1
        lsan_results[self.pid][self.lsan_check_epoch - 1] = self
        logging.info(self)
```
`LSANResult`在构造对象后会将对象按照`pid`和`lsan_check_epoch`存储到全局字典`lsan_results`中，供后续处理。

##### `perf_buffer_poll_thread`
```python
# --- 快速接收线程的目标函数 ---
def perf_buffer_poll_thread(bpf):
    """
    这个线程的唯一职责：从Perf Buffer读取事件，放入全局队列。
    """
    def perf_event_callback(cpu, data, size):
        """这是由 bcc 调用的回调函数，它必须极快地返回。"""
        # 直接将原始事件数据放入队列，不做任何处理
        raw_alloc_event = bpf["alloc_events"].event(data)   # parse immediately
        raw_alloc_events.append(raw_alloc_event)

    with bpf_general_lock:
        # 打开 Perf Buffer 并将回调函数关联起来
        bpf["alloc_events"].open_perf_buffer(perf_event_callback, page_cnt=8192)
    
    # 循环轮询 Perf Buffer，直到收到停止信号
    # bcc 会在后台处理事件并调用我们的回调函数
    while not stop_signal.is_set():
        try:
            with bpf_general_lock:
                bpf.perf_buffer_poll(timeout=100)
        except Exception:
            logging.exception("Error in perf_buffer_poll_thread: ")
            break

    return
```
由于**分配事件的频率较高**，我们极大简化了回调函数`perf_event_callback`的逻辑，仅将原始事件数据放入全局队列`raw_alloc_events`，不做任何处理，以减少回调函数的执行时间，防止丢包。而后续的处理工作交给数据处理线程`trace_alloc_events`完成。

### 数据处理
`trace_alloc_events`是`sampler.py`中负责数据处理的关键线程，提取出时序特征供后续进行模型训练。
`dataproc.py`是数据处理的核心模块，实现了所有有关数据处理的function。

鉴于分配事件的数量庞大，`trace_alloc_events`内部采用了**多线程编程**加快了数据处理速度。
主要流程如下：
1. 16线程构造AllocEvent
2. 单线程排序alloc_events和计算leak bytes
3. 32线程提取初级特征和组织数据结构
4. 单线程为初级特征提取泄漏字节数
5. 32线程提取Instantaneous和Window特征(final features)
6. 单线程写入文件

#### 重要数据结构
```python
alloc_events = {}           # 存储构造AllocEvent对象，id -> list of alloc events
junior_features = {}        # 存储初级特征，id -> epoch -> features dict
final_features = {}         # 存储最终特征，id -> epoch -> features dict
```

#### 构造AllocEvent
```python
def processing_raw_data(thread, bpf):
    # 根据线程号计算该线程处理的事件范围
    data_num = len(raw_alloc_events) / RAW_DATA_THREAD_NUM
    if thread == RAW_DATA_THREAD_NUM - 1:
        raw_alloc_events_to_process = raw_alloc_events[int(thread * data_num):] # 如果是最后一个线程，处理剩下所有数据
    else:
        raw_alloc_events_to_process = raw_alloc_events[int(thread * data_num):int((thread + 1) * data_num)]

    # 处理分配事件，并将分配事件与泄漏结果关联
    for alloc_data in raw_alloc_events_to_process:
        # 检查是否是有效数据
        # ...validate data..

        # 创建 AllocEvent 对象
        alloc_event = AllocEvent(
            pid=alloc_data.pid,
            timestamp=alloc_data.timestamp,
            addr=alloc_data.addr,
            size=alloc_data.size,
            alloc_type=alloc_data.alloc_type,
            # alloc_site=alloc_data.alloc_site,
            prev_ptr=alloc_data.prev_ptr,
            prev_timestamp=alloc_data.prev_timestamp  # paired alloc's timestamp
        )
    
        # insert into global alloc_events dict
        with alloc_events_list_lock:
            if alloc_event.pid not in alloc_events.keys():
                alloc_events[alloc_event.pid] = []
            alloc_events[alloc_event.pid].append(alloc_event)
```

#### 排序和计算leak bytes
```python
def sort_alloc_events_and_calculate_leak_bytes():
    # sort the alloc_events by timestamp
    for process_alloc_events in alloc_events.values():
        process_alloc_events.sort(key=lambda x: x.timestamp)

    # calculate leak bytes for each lsan_result
    for lsan_check_epochs in lsan_results.values():
        sorted_epochs = sorted(lsan_check_epochs.keys())
        if not sorted_epochs:
            continue

        for epoch in sorted_epochs:
            lsan_result = lsan_check_epochs[epoch]
            prev_result = lsan_check_epochs.get(epoch - 1, None)
            
            if prev_result:
                # 计算泄漏字节数
                lsan_result.leak_bytes = lsan_result.raw_leak_bytes - prev_result.raw_leak_bytes
            else:
                lsan_result.leak_bytes = lsan_result.raw_leak_bytes  # 第一个epoch的泄漏字节数就是原始值    
```

#### 提取初级特征和组织数据结构
```python
def preprocessing_alloc_events(thread, bpf, f):
    # 提取特征
    for pid, process_alloc_events in alloc_events.items():
        # 分割处理列表
        # ...slice...

        for alloc_event in events_to_process:
            # 保存分配事件到文件
            with alloc_events_lock:
                f.write("\n=============================alloc events=============================\n")
                if alloc_event.alloc_type == 2:  # realloc
                    f.write(f"PID: {pid}, Timestamp: {alloc_event.timestamp}, Type: {alloc_types[alloc_event.alloc_type]}, Size: {alloc_event.size}, Address: {alloc_event.addr}, Previous Pointer: {alloc_event.prev_ptr}\n")
                else:
                    f.write(f"PID: {pid}, Timestamp: {alloc_event.timestamp}, Type: {alloc_types[alloc_event.alloc_type]}, Size: {alloc_event.size}, Address: {alloc_event.addr}\n")

            # 提取初级特征并组织数据结构
            extract_junior_features(alloc_event)
```

其中`extract_junior_features`函数负责提取初级特征，代码如下：
```python
def extract_junior_features(alloc_event: AllocEvent):
    # ...existing code...
    # 组织数据结构
    with junior_features_lock:
        # 确保进程存在（简化版本）
        if pid not in junior_features.keys():
            junior_features[pid] = {}
    with final_features_lock:
        # 确保进程存在（简化版本）
        if pid not in final_features.keys():
            final_features[pid] = {}
        
    # 计算当前epoch
    current_epoch = calculate_epoch(processes[pid]['start_timestamp'], alloc_event.timestamp)
    current_process = junior_features[pid]
    
    # 确保epoch存在
    with junior_features_lock:
        if current_epoch not in current_process.keys():
            current_process[current_epoch] = {
                "num_allocs": 0,
                "num_frees": 0,
                "size_alloc": 0,
                "size_free": 0,
                "lifetime_free": 0,
            }
    
        # 更新epoch数据
        if alloc_type != FREE:
            current_process[current_epoch]["num_allocs"] += 1
            current_process[current_epoch]["size_alloc"] += alloc_event.size

        else:
            current_process[current_epoch]["num_frees"] += 1
            current_process[current_epoch]["size_free"] += alloc_event.size

        # 计算lifetime_free
        if (alloc_type == REALLOC or alloc_type == FREE) and alloc_event.prev_timestamp > 0:
            epoch_duration = calculate_epoch(alloc_event.prev_timestamp, alloc_event.timestamp)
            current_process[current_epoch]["lifetime_free"] += epoch_duration
```

可以看到junior_features主要包含以下特征：
```python
[
    "num_allocs",    # 当前epoch的分配次数
    "num_frees",     # 当前epoch的释放次数
    "size_alloc",    # 当前epoch的分配总大小
    "size_free",     # 当前epoch的释放总大小
    "lifetime_free", # 当前epoch释放内存块的生命周期总和
]
```

#### 提取Instantaneous和Window特征
```python
def extract_leak_bytes_for_junior_features():
    for pid, process_junior_features in junior_features.items():
        for epoch, features in process_junior_features.items():
            # 根据当前epoch，获取对应的LSAN结果
            lsan_result = lsan_results.get(pid, {}).get(epoch, None)
            if lsan_result:
                features['leak_bytes'] = lsan_result.leak_bytes
            else:
                features['leak_bytes'] = 0  # 如果没有LSAN结果，设置为0

```

#### 提取最终特征
```python
def processing_alloc_events(thread, bpf, f):
    for pid, process_junior_features in junior_features.items():
        # 分割处理列表
        # ...slice...
        for epoch in junior_features_to_process:
            extract_features(pid, epoch)
```

其中`extract_features`函数负责提取最终特征，代码如下：
```python
def extract_features(pid, current_epoch):
    # 提取特征
    features = extract_final_features(pid, current_epoch)

    # 存储到final_features结构中
    with final_features_lock:
        if features:
            final_features[pid][current_epoch] = features
    
    return features

def extract_final_features(pid, current_epoch):
    # 1. 即时特征 - 当前epoch
    instantaneous_features = extract_instantaneous_features(pid, current_epoch)
    
    # 2. 滑动窗口特征 - 最近5个epoch
    window_features = extract_window_features(pid, current_epoch)

    # 合并所有特征
    all_features = {
        **instantaneous_features,
        **window_features,
    }
    
    return all_features

def extract_instantaneous_features(pid, current_epoch):
    """即时特征 - 仅依赖当前epoch数据"""
    current_data = junior_features[pid][current_epoch]
    
    features = {
        # 衍生即时特征
        'current_alloc_free_ratio': current_data.get('num_allocs', 0) / max(current_data.get('num_frees', 1), 1),
        'current_size_ratio': current_data.get('size_alloc', 0) / max(current_data.get('size_free', 1), 1),
    }

    return features

def extract_window_features(pid, current_epoch, window_size=WINDOW_SIZE):
    """滑动窗口特征 - 最近window_size个epoch"""
    window_epochs = sorted([epoch for epoch in junior_features[pid].keys() if epoch <= current_epoch])[-window_size:]
    
    # 收集窗口内的数据
    window_allocs = []
    # ...existing code...
    
    for epoch in window_epochs:
        epoch_data = junior_features[pid][epoch]
        net_memory = epoch_data.get('size_alloc', 0) - epoch_data.get('size_free', 0)
        
        window_allocs.append(epoch_data.get('num_allocs', 0))
        # ...existing code...
    
    features = {
        # 趋势特征
        'alloc_trend_in_window': calculate_trend(window_allocs),
        'free_trend_in_window': calculate_trend(window_frees),
        'memory_trend_in_window': calculate_trend(window_net_memory),
        'object_trend_in_window': calculate_trend(window_net_objects),
        
        # 波动性特征
        'alloc_volatility_in_window': np.std(window_allocs) if len(window_allocs) > 1 else 0,
        'memory_volatility_in_window': np.std(window_net_memory) if len(window_net_memory) > 1 else 0,
        
        # 窗口内平衡特征
        'window_alloc_free_ratio': sum(window_allocs) / max(sum(window_frees), 1),
        'window_size_ratio': sum(window_size_alloc) / max(sum(window_size_free), 1),
        
        # net memory相关特征
        'positive_net_mem_epochs_ratio_in_window': positive_net_mem_epochs / max(len(window_epochs), 1) if len(window_epochs) > 0 else 0,
        'zero_alloc_epochs_ratio_in_window': zero_alloc_epochs / max(len(window_epochs), 1) if len(window_epochs) > 0 else 0,

        # lifetime_free ratio
        'lifetime_free_ratio_in_window': sum(window_lifetime_free) / max(len(window_epochs), 1),

        # Peak and Extremity Features
        'peak_to_avg_net_memory_ratio_in_window': (max(window_net_memory) / max(np.mean(window_net_memory), 1)) if np.mean(window_net_memory) > 0 else 0,
        'peak_to_ave_allocs_ratio_in_window': (max(window_allocs) / max(np.mean(window_allocs), 1)) if np.mean(window_allocs) > 0 else 0,
        'peak_to_ave_lifetime_free_ratio_in_window': (max(window_lifetime_free) / max(np.mean(window_lifetime_free), 1)) if np.mean(window_lifetime_free) > 0 else 0,
    }

    # 提取leak bytes
    features['leak_bytes'] = junior_features[pid][current_epoch]['leak_bytes']

    return features

```

由上可知，最终特征`final_features`包含了以下特征：
```python
# This is the single source of truth for feature order and content.
[
    # 即时特征(当前epoch特征)
    'current_alloc_free_ratio',                     # 当前分配释放次数比率
    'current_size_ratio',                           # 当前分配释放大小比率

    # 窗口特征(最近window_szie个epoch的综合特征)
    'alloc_trend_in_window',                        # 分配次数趋势
    'free_trend_in_window',                         # 释放次数趋势
    'memory_trend_in_window',                       # 新增内存大小变化趋势
    'object_trend_in_window',                       # 新增内存块数量变化趋势
    'alloc_volatility_in_window',                   # 分配次数波动性
    'memory_volatility_in_window',                  # 新增内存大小波动性
    'window_alloc_free_ratio',                      # 窗口内分配释放次数比率
    'window_size_ratio',                            # 窗口内分配释放大小比率
    'positive_net_mem_epochs_ratio_in_window',      # 正净内存epoch比例
    'zero_alloc_epochs_ratio_in_window',            # 零分配epoch比例
    'lifetime_free_ratio_in_window',                # 窗口内所有释放内存生命周期总和与window_size的比率
    'peak_to_avg_net_memory_ratio_in_window',       # 窗口内最高净内存与平均净内存的比率
    'peak_to_ave_allocs_ratio_in_window',           # 窗口内最高分配次数与平均分配次数的比率
    'peak_to_ave_lifetime_free_ratio_in_window',    # 窗口内最高生命周期释放内存与平均生命周期释放内存的比率
]
```

#### 数据处理主线程
数据处理主线程(`trace_alloc_events`)关键逻辑如下：
```python
def trace_alloc_events():
    # 16线程处理原始数据
    thread_list = []
    for thread in range(RAW_DATA_THREAD_NUM):
        # 创建并启动处理线程
        processing_thread = threading.Thread(target=processing_raw_data, args=(thread, bpf))
        processing_thread.start()
        thread_list.append(processing_thread)
    for thread in thread_list:
        thread.join()

    # 单线程排序和计算泄漏字节数
    sort_alloc_events_and_calculate_leak_bytes()

    # 32线程提取初级特征和组织数据结构
    thread_list = []
    with open(alloc_events_log_path + alloc_events_log_filename, "w") as f:
        for thread in range(ALLOC_EVENTS_THREAD_NUM):
            # 创建并启动特征提取线程
            processing_thread = threading.Thread(target=preprocessing_alloc_events, args=(thread, bpf, f))
            processing_thread.start()
            thread_list.append(processing_thread)
        for thread in thread_list:
            thread.join()

    # 单线程为初级特征提取泄漏字节数
    extract_leak_bytes_for_junior_features()

    # 32线程提取Instantaneous和Window特征
    thread_list = []
    for thread in range(ALLOC_EVENTS_THREAD_NUM):
        # 创建并启动特征提取线程
        processing_thread = threading.Thread(target=processing_alloc_events, args=(thread, bpf, f))
        processing_thread.start()
        thread_list.append(processing_thread)
    for thread in thread_list:
        thread.join()

    # 单线程保存特征数据
    save_features()
```

### 模型训练
`sampler.py`的`main`线程会在按下`Ctrl+C`时退出前面的所有线程，触发模型训练流程。
`model.py`是模型训练的核心模块，实现了模型训练、筛选模型、保存模型、加载模型的全部function。

训练采用了**LightGBM**模型，适合进行**滑动窗口特征分析**并进行时间序列预测。
```python
def train_model(all_features, test_size=0.2, model_type='RandomForest', training_type='Classification'):
    # ...existing code...
    
    if not all_features:
        logging.info("No training samples provided")
        return None

    # 构建特征矩阵和标签向量
    feature_vectors = []
    labels = []
    
    # 获取特征向量，和leak bytes标签
    for pid, epochs in all_features.items():
        for epoch_data in epochs.values():
            leak_bytes = epoch_data.get('leak_bytes', 0)

            # filter out sample with negative value
            if leak_bytes >= 0:
                # --- CRITICAL FIX: Build feature vector using the authoritative list ---
                # This guarantees the order is always correct and handles missing features gracefully.
                current_feature_vector = [epoch_data.get(feature_name, 0) for feature_name in ALL_FEATURE_NAMES]
                feature_vectors.append(current_feature_vector)

                if training_type == 'Regression':
                    # The label extraction can remain the same
                    labels.append(leak_bytes)
                elif training_type == 'Classification':
                    # transform the leak bytes into boolean
                    labels.append(leak_bytes > 0)
    
    if not feature_vectors:
        logging.info("No valid feature vectors extracted")
        return None
    
    # 转换为numpy数组
    X = np.array(feature_vectors)
    y = np.array(labels)
    
    # 分割训练和测试集
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=test_size, random_state=42,
        stratify=y if training_type == 'Classification' else None  # stratify attr is not fit for regression tasks
    )
    
    # 特征标准化
    scaler = StandardScaler()
    X_train_scaled = scaler.fit_transform(X_train)
    X_test_scaled = scaler.transform(X_test)
    
    # 选择和训练模型
    if model_type == 'LightGBM':  
        if training_type == 'Classification':
            from lightgbm import LGBMClassifier
            from sklearn.metrics import accuracy_score, classification_report

            model = LGBMClassifier(
                n_estimators=100,
                random_state=42,
                verbosity=-1  # suppress warnings
            )
            model.fit(X_train_scaled, y_train)

            # 评估
            y_pred = model.predict(X_test_scaled)
            accuracy = accuracy_score(y_test, y_pred)
            class_report = classification_report(y_test, y_pred, output_dict=True)

            # Format the classification_report dict as a table
            # ...logging classification report...

            f1_true = class_report.get('True', {}).get('f1-score', None)
            f1_false = class_report.get('False', {}).get('f1-score', None)
    
    # 特征重要性分析
    # ...analyzing feature importance...
    
    # 构建模型artifacts
    model_artifacts = {
        # ...existing code...
    }
    
    # 保存模型到文件
    save_model_artifacts(model_artifacts, model_type)
    
    return model_artifacts

def save_model_artifacts(model_artifacts, model_type):
    """保存模型artifacts到文件"""
    # ...saving model artifacts...

    # 根据accuracy筛选出模型的Tier
    evaluate_model_tier(model_artifacts, model_dir)
```

可以看到模型保存的最后会筛选模型到[model/selected](../system/model/selected)中的T0、T1或T2目录中。
模型的Tier是根据`f1-score_true`和`f1-score_false`来决定的：
- T0: `f1-score_true >= 0.9` and `f1-score_false >= 0.9`
- T1: `(f1-score_true >= 0.9 and f1-score_false >= 0.85) or (f1-score_false >= 0.9 and f1-score_true >= 0.85)`
- T2: `f1-score_true >= 0.85 and f1-score_false >= 0.85`
- 其它情况不保存模型。
如果模型不满足任何Tier的条件，则不会保存模型。
以下是`evaluate_model_tier`函数的实现：
```python
def evaluate_model_tier(model_artifacts, model_dir):
    """根据accuracy筛选出模型的Tier"""
    """评估模型的Tier，并将其移动到对应的Tier目录"""
    f1_true = model_artifacts['training_info']['result'].get('f1-score_true', None)
    f1_false = model_artifacts['training_info']['result'].get('f1-score_false', None)

    t0_dir = os.path.join(SELECTED_DIR, 'T0')
    t1_dir = os.path.join(SELECTED_DIR, 'T1')
    t2_dir = os.path.join(SELECTED_DIR, 'T2')

    for d in [t0_dir, t1_dir, t2_dir]:
        if not os.path.exists(d):
            os.makedirs(d)

    # Only move if both f1_true and f1_false are not None and are numbers
    if isinstance(f1_true, (int, float)) and isinstance(f1_false, (int, float)):
        if f1_true >= 0.9 and f1_false >= 0.9:
            tier_dir = t0_dir
        elif (f1_true >= 0.9 and f1_false >= 0.85) or (f1_false >= 0.9 and f1_true >= 0.85):
            tier_dir = t1_dir
        elif f1_true >= 0.85 and f1_false >= 0.85:
            tier_dir = t2_dir
        else:
            tier_dir = None
        if tier_dir and os.path.exists(model_dir):
            import shutil
            shutil.move(model_dir, tier_dir)
            os.system(f"sudo chown -R $USER:$USER {os.path.join(tier_dir, os.path.basename(model_dir))}")
```
### 实际部署
`sampler.py`是系统采样器的实际部署脚本，在**在运行时进行数据分析**。在采样器中，跟踪线程`trace_alloc_events`会**定时从`raw_alloc_events`**中取样、提取特征：
```python
# trace the allocation events
def trace_alloc_events(bpf, args):
    try:
        print("Start tracing and analyzing allocation events...\n")
        logging.info("Start tracing and analyzing allocation events...\n")

        while not stop_signal.is_set():
            # 处理原始分配事件数据
            for pid, process_raw_alloc_events in raw_alloc_events.items():
                with processes_lock:
                    if pid not in processes.keys():
                        continue

                # clear the alloc_events
                alloc_events[pid] = []
                # clear the junior features
                junior_features[pid] = {}

                while not process_raw_alloc_events.empty():
                    try:
                        raw_alloc_event = process_raw_alloc_events.get(timeout=0.1)  # 阻塞获取，超时0.1秒
                    except queue.Empty:
                        continue

                    alloc_event = AllocEvent(
                        pid=raw_alloc_event.pid,
                        timestamp=raw_alloc_event.timestamp,
                        addr=raw_alloc_event.addr,
                        size=raw_alloc_event.size,
                        alloc_type=raw_alloc_event.alloc_type,
                        # alloc_site=raw_alloc_event.alloc_site,
                        prev_ptr=raw_alloc_event.prev_ptr,
                        prev_timestamp=raw_alloc_event.prev_timestamp  # paired alloc's timestamp
                    )
                    alloc_events[pid].append(alloc_event)

                if len(alloc_events[pid]) == 0:
                    time.sleep(0.08)  # 取样周期：80ms
                    continue

                logging.info(f"Found {len(alloc_events[pid])} alloc events for PID: {pid}, start extracting features...")
                # extract junior features
                logging.info(f"AllocEvent构造完成，开始提取特征，PID: {pid}, AllocEvent数量: {len(alloc_events[pid])}")
                extract_junior_features_run_time(alloc_events[pid])
                # extract instantaneous and window features
                logging.info(f"提取初级特征完成，PID: {pid}, Epoch数量：{len(junior_features[pid].keys())}，开始提取最终特征...")
                current_final_features = extract_features_run_time(pid)    # 设置is_runtime=True，表示这是运行时提取，不需要提取leak bytes
                # logging.info(current_final_features)
                # put final features into queue
                logging.info(f"提取最终特征完成，PID: {pid}, Epoch数量：{len(junior_features[pid].keys())}，插入到最终特征Queue中...")
                final_features_queue.put((pid, current_final_features))
                if args.sync_send_signal:
                    # 如果是同步发送信号，则直接发送信号
                    sending_signal(pid)

            time.sleep(0.08) # 取样周期：约80ms
            
        # store the allocation events and the analysis results in a file
        logging.info(f"Stop Tracing and Data collected and saved to {log_filename}\n")

    except Exception as e:
        logging.exception(f"Error in trace_alloc_events: {e}")
        stop_signal.set()
        return

    return

```
可以看到，不同于模型训练过程，特征提取全部采用单线程完成，以减少线程切换带来的开销。同时在每次采样前清空`alloc_events`和`junior_features`，以节省内存，提升处理速度。

在处理循环的最后，采样器会将提取的特征放入`final_features_queue`中，供`model_analyzing()`函数处理：
```python
check_info = {} # pid -> check_info: {'check_times': int, 'leak_times': int}
def model_analyzing(args):
    """模型分析入口函数"""
    while not stop_signal.is_set():
        try:
            # 等待直到队列中有数据
            pid, current_final_features = final_features_queue.get(timeout=1)
            logging.info(f"从队列中获取到PID: {pid}的最终特征，开始执行模型分析...")

            with processes_lock:
                if pid not in processes.keys():
                    logging.warning(f"PID {pid} has no final features, skipping...")
                    continue

            current_feature_vector = [current_final_features.get(feature_name, 0) for feature_name in ALL_FEATURE_NAMES]
            df = pd.DataFrame([current_feature_vector], columns=ALL_FEATURE_NAMES)

            # 标准化处理
            scaled_features = SCALER.transform(df)
            # 进行模型分析
            result = MODEL.predict(scaled_features)

            # update check_info
            if pid not in check_info.keys():
                check_info[pid] = {'check_times': 0, 'leak_times': 0}
            check_info[pid]['check_times'] += 1

            if bool(result[0]):
                check_info[pid]['leak_times'] += 1
                logging.info(f"检测到内存泄漏，向进程 {pid} 发送信号...")
                # if not args.sync_send_signal:
                #     sending_signal(pid)

            logging.info(f"Model prediction for PID {pid}: {bool(result[0])}")

        except queue.Empty:
            time.sleep(0)
            continue
        except Exception as e:
            logging.exception(f"Error in model_analyzing: {e}")
            stop_signal.set()
            return

        time.sleep(0)

    return
```
线程对`final_features_queue`进行轮询，获取特征进行**标准化**，输入模型进行预测。如果检测到内存泄漏，则发送信号给目标进程。
