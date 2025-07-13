#include <ctime>
#include <fstream>
#include <iostream>
#include <string>
#include <cstring>
#include <thread>
#include <sstream>
#include <unistd.h>
#include <chrono>
#include <fcntl.h>
#include <ext/stdio_filebuf.h>
#include <sys/stat.h>
#include <bpf/bpf.h>
#include <bpf/libbpf.h>
#include <linux/types.h>

using namespace std;

typedef unsigned long int u64;

struct process_info {
    u64 pid;
    u64 total_allocs;
    u64 start_timestamp;
    u64 run_time;
    u64 max_size;
    int is_end;
};

int set_target_process() {
    int map_fd = bpf_obj_get("/sys/fs/bpf/target_processes");
    if (map_fd < 0) {
        std::cerr << "Failed to open target_processes map: " << strerror(errno);
        return 1; 
    }

    int pid = getpid(); // Get the current process ID
    uint64_t pid_key = static_cast<uint64_t>(pid);

    // 获取当前时间点（高精度时钟）
    auto now = std::chrono::high_resolution_clock::now();
    // 转换为纳秒时间戳
    auto ns = std::chrono::time_point_cast<std::chrono::nanoseconds>(now);
    auto timestamp = (unsigned long) ns.time_since_epoch().count();

    struct process_info process_i = {
        .pid = (u64) pid,
        .total_allocs = 0,
        .start_timestamp = timestamp,
        .run_time = 0,
        .max_size = 0,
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

    // 获取当前时间点（高精度时钟）
    auto now = std::chrono::high_resolution_clock::now();
    // 转换为纳秒时间戳
    auto ns = std::chrono::time_point_cast<std::chrono::nanoseconds>(now);
    auto timestamp = (u64) ns.time_since_epoch().count();

    if (!process_i) {
        std::cout << "Process information not found: PID = " << pid << std::endl;
        return 1;
    }

    process_i->run_time = timestamp - process_i->start_timestamp;
    process_i->is_end = 1;
    
    bpf_map_update_elem(map_fd, &pid_key, process_i, BPF_ANY);

    std::cout << "Target process set successfully: PID = " << pid << std::endl;

    return 0;
}
