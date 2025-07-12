#include <fstream>
#include <iostream>
#include <string>
#include <cstring>
#include <thread>
#include <sstream>
#include <unistd.h>
#include <vector>
#include <fcntl.h>
#include <ext/stdio_filebuf.h>
#include <sys/stat.h>
#include <bpf/bpf.h>
#include <bpf/libbpf.h>
#include <linux/types.h>

using namespace std;

typedef unsigned long int u64;

struct process_info {
    int pid;
    u64 max_size;
};

int set_target_process() {
    int map_fd = bpf_obj_get("/sys/fs/bpf/target_processes");
    if (map_fd < 0) {
        std::cerr << "Failed to open target_processes map: " << strerror(errno);
        return 1; 
    }

    int pid = getpid(); // Get the current process ID
    uint64_t pid_key = static_cast<uint64_t>(pid);

    struct process_info process_i = {
        .pid = pid,
        .max_size = 0,
    };

    bpf_map_update_elem(map_fd, &pid_key, &process_i, BPF_ANY);

    std::cout << "Target process set successfully: PID = " << pid << std::endl;

    return 0;
}