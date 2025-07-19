#include "sampler.h"

/* 锁文件路径 - 使用用户特定目录避免权限冲突 */
#define LOCK_FILE_PATH "/tmp/target_processes_lock_%d"

/* 获取进程锁，防止并发写入竞态条件 */
int acquire_process_lock(void) {
    char lock_path[256];
    /* 使用用户ID创建独特的锁文件路径 */
    snprintf(lock_path, sizeof(lock_path), LOCK_FILE_PATH, getuid());
    
    int lock_fd = open(lock_path, O_CREAT | O_RDWR, 0666);
    if (lock_fd < 0) {
        /* 如果用户目录锁失败，尝试使用进程特定的锁 */
        snprintf(lock_path, sizeof(lock_path), "/tmp/target_processes_lock_pid_%d", getpid());
        lock_fd = open(lock_path, O_CREAT | O_RDWR, 0666);
        if (lock_fd < 0) {
            perror("Failed to open lock file");
            return -1;
        }
    }
    
    /* 使用非阻塞排他锁，避免长时间等待 */
    if (flock(lock_fd, LOCK_EX | LOCK_NB) < 0) {
        if (errno == EWOULDBLOCK) {
            /* 如果锁被占用，等待短时间后重试 */
            close(lock_fd);
            usleep(1000); /* 等待1毫秒 */
            
            lock_fd = open(lock_path, O_CREAT | O_RDWR, 0666);
            if (lock_fd < 0) {
                perror("Failed to reopen lock file");
                return -1;
            }
            
            if (flock(lock_fd, LOCK_EX) < 0) {
                perror("Failed to acquire lock after retry");
                close(lock_fd);
                return -1;
            }
        } else {
            perror("Failed to acquire lock");
            close(lock_fd);
            return -1;
        }
    }
    
    return lock_fd;
}

/* 释放进程锁 */
void release_process_lock(int lock_fd) {
    if (lock_fd >= 0) {
        flock(lock_fd, LOCK_UN);
        close(lock_fd);
    }
}

/* 获取单调递增的纳秒时间戳 */
uint64_t get_monotonic_ns(void) {
    struct timespec ts;
    /* 使用 CLOCK_MONOTONIC 确保单调性 */
    if (clock_gettime(CLOCK_MONOTONIC, &ts) == -1) {
        perror("clock_gettime");
        return 0;
    }
    return ((uint64_t)ts.tv_sec * 1000000000ULL) + (uint64_t)ts.tv_nsec;
}

int set_target_process(void) {
    /* 获取锁以防止竞态条件 */
    int lock_fd = acquire_process_lock();
    if (lock_fd < 0) {
        fprintf(stderr, "Failed to acquire process lock, continuing without lock\n");
        /* 不返回错误，继续尝试写入 BPF map */
    }
    
    int map_fd = bpf_obj_get("/sys/fs/bpf/target_processes");
    if (map_fd < 0) {
        fprintf(stderr, "Warning: Failed to open target_processes map: %s\n", strerror(errno));
        fprintf(stderr, "This may be normal if BPF monitoring is not active\n");
        if (lock_fd >= 0) {
            release_process_lock(lock_fd);
        }
        /* 打印成功信息，让程序继续运行 */
        printf("Target process noted (BPF map unavailable): PID = %d\n", getpid());
        return 0;  /* 返回成功，让程序继续 */
    }

    int pid = getpid(); /* Get the current process ID */
    uint64_t pid_key = (uint64_t)pid;

    struct process_info process_i = {
        .pid = (u64) pid,
        .start_timestamp = (u64) get_monotonic_ns(),
        .is_end = 0,
    };

    int result = bpf_map_update_elem(map_fd, &pid_key, &process_i, BPF_ANY);
    close(map_fd);
    
    /* 释放锁 */
    if (lock_fd >= 0) {
        release_process_lock(lock_fd);
    }
    
    if (result != 0) {
        fprintf(stderr, "Warning: Failed to update BPF map: %s\n", strerror(errno));
        printf("Target process noted (BPF update failed): PID = %d\n", pid);
        return 0;  /* 返回成功，让程序继续 */
    }

    printf("Target process set successfully: PID = %d\n", pid);
    return 0;
}

int set_process_terminated(void) {
    /* 获取锁以防止竞态条件 */
    int lock_fd = acquire_process_lock();
    if (lock_fd < 0) {
        fprintf(stderr, "Failed to acquire process lock, continuing without lock\n");
    }
    
    int map_fd = bpf_obj_get("/sys/fs/bpf/target_processes");
    if (map_fd < 0) {
        fprintf(stderr, "Warning: Failed to open target_processes map: %s\n", strerror(errno));
        if (lock_fd >= 0) {
            release_process_lock(lock_fd);
        }
        printf("Target process termination noted (BPF map unavailable): PID = %d\n", getpid());
        return 0;  /* 返回成功 */
    }

    int pid = getpid(); /* Get the current process ID */
    uint64_t pid_key = (uint64_t)pid;

    struct process_info* process_i = (struct process_info*)malloc(sizeof(struct process_info));
    if (!process_i) {
        fprintf(stderr, "Memory allocation failed\n");
        close(map_fd);
        if (lock_fd >= 0) {
            release_process_lock(lock_fd);
        }
        return 0;  /* 即使失败也不阻止程序继续 */
    }

    if (bpf_map_lookup_elem(map_fd, &pid_key, process_i) != 0) {
        printf("Process information not found: PID = %d\n", pid);
        free(process_i);
        close(map_fd);
        if (lock_fd >= 0) {
            release_process_lock(lock_fd);
        }
        return 0;  /* 返回成功 */
    }

    process_i->is_end = 1;
    
    int result = bpf_map_update_elem(map_fd, &pid_key, process_i, BPF_ANY);
    
    close(map_fd);
    free(process_i);
    if (lock_fd >= 0) {
        release_process_lock(lock_fd);
    }
    
    if (result != 0) {
        fprintf(stderr, "Warning: Failed to update BPF map: %s\n", strerror(errno));
        printf("Target process termination noted (BPF update failed): PID = %d\n", getpid());
        return 0;  /* 返回成功 */
    }

    printf("Target process terminated successfully: PID = %d\n", getpid());
    return 0;
}
