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

int open_write_file_without_blocking(const std::string& path) {
    int fd = open(path.c_str(), O_WRONLY | O_NONBLOCK);

    if (fd < 0) {
        std::cerr << "Failed to open file " << path << " for writing: "
                    << strerror(errno) << std::endl;
        return -1; // Return -1 on failure
    }

    return fd;
}

int open_read_file_without_blocking(const std::string& path) {
    int fd = open(path.c_str(), O_RDONLY | O_NONBLOCK);

    if (fd < 0) {
        std::cerr << "Failed to open file " << path << " for reading: "
                    << strerror(errno) << std::endl;
        return -1; // Return -1 on failure
    }
    return fd; // Return file descriptor on success
}

// set the current process as the target process for sampling
int set_target_process_old() {
    std::cout << "Setting the current process as the target process for sampling..." << std::endl;
    
    int request_fd = open_write_file_without_blocking("/tmp/new_added_processes_response_fifo");

    int pid = getpid(); // Get the current process ID
    std::string message = std::to_string(pid) + ' ' + '0' + '\n'; // Convert PID to string

    write(request_fd, message.c_str(), sizeof(message.c_str()));
    close(request_fd);

    time_t timer;
    time_t timeout = 5 + std::time(&timer); // 5 second timeout
    while (true) {
        std::time(&timer);
        if (timer > timeout) {
            std::cerr << "Timeout while waiting for the target process to be set." << std::endl;
            return 1; // Timeout occurred
        }

        int response_fd = open_read_file_without_blocking("/tmp/new_added_processes_response_fifo");
        __gnu_cxx::stdio_filebuf<char> filebuf(response_fd, std::ios::in);
        std::istream response_fd_stream(&filebuf);
        vector<std::string> new_added_list;
        std::string line;

        while (getline(response_fd_stream, line, '\n')) {

            std::istringstream ss(line);
            std::string property;
            vector<std::string> properties;

            while (getline(ss, property, ' ')) {
                properties.push_back(property);
            }

            if (pid == stoi(properties[0]) && properties[1] == "1") {
                close(response_fd);
                std::cout << "Target process set successfully: PID = " << pid << std::endl;

                return 0; // Successfully set the target process, then return and start executing
            }

            //if not success, just write the added list back
            new_added_list.push_back(line);
        };

        int request_fd = open_write_file_without_blocking("/tmp/new_added_processes_request_fifo");
        for (const auto& item : new_added_list) {
            string str = item + '\n';
            write(request_fd, str.c_str(), sizeof(item.c_str()));
        }

        close(request_fd);
        // yield
        std::this_thread::yield();
    }

    return 0;
}

int set_target_process_inner(int* signal) {
    time_t timer;
    time_t timeout = 5 + std::time(&timer); // 5 second timeout
    while (true) {
        std::time(&timer);
        if (timer > timeout) {
            std::cerr << "Timeout while waiting for the target process to be set." << std::endl;
            return 1; // Timeout occurred
        }

        if (*signal == 1) {
            std::cout << "Target process set successfully. Start running program." << std::endl;
            delete signal; // Clean up
            return 0; // Successfully set the target process, then return and start executing
        }
    }

    return 0;
}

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