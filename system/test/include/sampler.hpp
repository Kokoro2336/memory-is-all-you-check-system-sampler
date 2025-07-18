#ifndef SAMPLER_H
#define SAMPLER_H

#include <time.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <sys/stat.h>
#include <bpf/bpf.h>
#include <bpf/libbpf.h>
#include <linux/types.h>
#include <stdint.h>
#include <errno.h>
#include <stdlib.h>

#define INJECTED_CODE   /* Set the current process as the target process for sampling */ \
                        if (set_target_process() != 0) {    \
                            fprintf(stderr, "Failed to set the target process.\n");  \
                            return 1;   \
                        }   \

typedef unsigned long int u64;

struct process_info {
    u64 pid;
    u64 start_timestamp;
    int is_end;
};

/* 获取单调递增的纳秒时间戳 */
uint64_t get_monotonic_ns() {
    struct timespec ts;
    /* 使用 CLOCK_MONOTONIC 确保单调性 */
    if (clock_gettime(CLOCK_MONOTONIC, &ts) == -1) {
        perror("clock_gettime");
        return 0;
    }
    return (uint64_t)ts.tv_sec * 1000000000ULL + (uint64_t)ts.tv_nsec;
}

int set_target_process() {
    int map_fd = bpf_obj_get("/sys/fs/bpf/target_processes");
    if (map_fd < 0) {
        fprintf(stderr, "Failed to open target_processes map: %s\n", strerror(errno));
        return 1; 
    }

    int pid = getpid(); /* Get the current process ID */
    uint64_t pid_key = (uint64_t)pid;

    struct process_info process_i = {
        .pid = (u64) pid,
        .start_timestamp = (u64) get_monotonic_ns(),
        .is_end = 0,
    };

    bpf_map_update_elem(map_fd, &pid_key, &process_i, BPF_ANY);

    printf("Target process set successfully: PID = %d\n", pid);

    return 0;
}

int set_process_terminated() {
    int map_fd = bpf_obj_get("/sys/fs/bpf/target_processes");
    if (map_fd < 0) {
        fprintf(stderr, "Failed to open target_processes map: %s\n", strerror(errno));
        return 1; 
    }

    int pid = getpid(); /* Get the current process ID */
    uint64_t pid_key = (uint64_t)pid;

    struct process_info* process_i = malloc(sizeof(struct process_info));
    if (!process_i) {
        fprintf(stderr, "Memory allocation failed\n");
        return 1;
    }

    if (bpf_map_lookup_elem(map_fd, &pid_key, process_i) != 0) {
        printf("Process information not found: PID = %d\n", pid);
        free(process_i);
        return 1;
    }

    process_i->is_end = 1;
    
    bpf_map_update_elem(map_fd, &pid_key, process_i, BPF_ANY);

    printf("Target process terminated successfully: PID = %d\n", pid);

    free(process_i);
    return 0;
}

#endif /* SAMPLER_H */
