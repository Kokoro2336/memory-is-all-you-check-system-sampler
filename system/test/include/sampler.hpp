#include <ctime>
#include <iostream>
#include <cstring>
#include <unistd.h>
#include <fcntl.h>
#include <ext/stdio_filebuf.h>
#include <sys/stat.h>
#include <bpf/bpf.h>
#include <bpf/libbpf.h>
#include <linux/types.h>
#include <chrono>

using namespace std;

typedef unsigned long int u64;

struct process_info {
    u64 pid;
    u64 start_timestamp;
    int is_end;
};

// 获取单调递增的纳秒时间戳
uint64_t get_monotonic_ns() {
    // 使用 steady_clock 确保单调性
    auto now = std::chrono::steady_clock::now();
    auto duration = now.time_since_epoch();
    return std::chrono::duration_cast<std::chrono::nanoseconds>(duration).count();
}

int set_target_process() {
    int map_fd = bpf_obj_get("/sys/fs/bpf/target_processes");
    if (map_fd < 0) {
        std::cerr << "Failed to open target_processes map: " << strerror(errno);
        return 1; 
    }

    int pid = getpid(); // Get the current process ID
    uint64_t pid_key = static_cast<uint64_t>(pid);

    struct process_info process_i = {
        .pid = (u64) pid,
        .start_timestamp = (u64) get_monotonic_ns(),
        .is_end = 0,
    };

    bpf_map_update_elem(map_fd, &pid_key, &process_i, BPF_ANY);

    std::cout << "Target process set successfully: PID = " << pid << std::endl;

    return 0;
}

int set_process_terminated() {
    int map_fd = bpf_obj_get("/sys/fs/bpf/target_processes");
    if (map_fd < 0) {
        std::cerr << "Failed to open target_processes map: " << strerror(errno);
        return 1; 
    }

    int pid = getpid(); // Get the current process ID
    uint64_t pid_key = static_cast<uint64_t>(pid);

    auto* process_i = new process_info();
    bpf_map_lookup_elem(map_fd, &pid_key, process_i);

    if (!process_i) {
        std::cout << "Process information not found: PID = " << pid << std::endl;
        return 1;
    }

    process_i->is_end = 1;
    
    bpf_map_update_elem(map_fd, &pid_key, process_i, BPF_ANY);

    std::cout << "Target process set successfully: PID = " << pid << std::endl;

    return 0;
}
