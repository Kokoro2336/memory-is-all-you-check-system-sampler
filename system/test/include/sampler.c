#define _BPF_SAMPLER_INTERNAL_
#include "sampler.h"
#include <sanitizer/lsan_interface.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <unistd.h>
#include <string.h>
#include <bpf/bpf.h>
#include <sys/file.h>
#include <errno.h>
#include <time.h>
#include <stdint.h>
#include <sys/syscall.h>

/* 如果没有LSAN，提供空实现 */
#if !HAS_LSAN
void __lsan_do_leak_check(void) {
    /* 空实现，什么都不做 */
}
#endif

/* LSAN信号处理相关的全局变量 */
struct sigaction old_sigaction;
volatile sig_atomic_t lsan_running = 0; /* 是否正在运行LSAN检测 */

/* 锁文件路径 - 使用用户特定目录避免权限冲突 */
#define LOCK_FILE_PATH "/tmp/target_processes_lock_%d"

int set_process_lsan_running(int state) {
    /* 获取锁以防止竞态条件 */
    int lock_fd = acquire_process_lock();
    if (lock_fd < 0) {
        fprintf(stderr, "Failed to acquire process lock, continuing without lock\n");
        /* 不返回错误，继续尝试写入 BPF map */
    }
    
    int map_fd = bpf_obj_get("/sys/fs/bpf/lsan_running_state");
    if (map_fd < 0) {
        fprintf(stderr, "Warning: Failed to open lsan_running_state map: %s\n", strerror(errno));
        fprintf(stderr, "This may be normal if BPF monitoring is not active\n");
        if (lock_fd >= 0) {
            release_process_lock(lock_fd);
        }
        /* 打印成功信息，让程序继续运行 */
        printf("LSAN state update noted (BPF map unavailable): PID = %d, state = %d\n", getpid(), state);
        return 0;  /* 返回成功，让程序继续 */
    }

    pid_t pid = getpid();
    pid_t tid = syscall(SYS_gettid);
    uint64_t pid_tgid = ((uint64_t)pid << 32) | (uint32_t)tid;
    uint32_t lsan_state = (uint32_t)state;

    int result = bpf_map_update_elem(map_fd, &pid_tgid, &lsan_state, BPF_ANY);
    close(map_fd);
    
    /* 释放锁 */
    if (lock_fd >= 0) {
        release_process_lock(lock_fd);
    }
    
    if (result != 0) {
        fprintf(stderr, "Warning: Failed to update lsan_running_state map: %s\n", strerror(errno));
        printf("LSAN state update noted (BPF update failed): PID = %d, TID = %d, state = %d\n", pid, tid, state);
        return 0;  /* 返回成功，让程序继续 */
    }

    printf("LSAN state set successfully: PID = %d, TID = %d, pid_tgid = %llu, state = %d\n", pid, tid, pid_tgid, state);
    return 0;
}

/* 清除BPF端的信号发送标志 */
void clear_signal_sent_flag(void) {
    /* 获取锁以防止竞态条件 */
    int lock_fd = acquire_process_lock();
    if (lock_fd < 0) {
        fprintf(stderr, "Failed to acquire process lock for clearing signal flag, continuing without lock\n");
        /* 不返回错误，继续尝试清除标志 */
    }
    
    int map_fd = bpf_obj_get("/sys/fs/bpf/signal_sent_flag");
    if (map_fd < 0) {
        printf("Warning: Failed to open signal_sent_flag map: %s\n", strerror(errno));
        printf("This may be normal if BPF monitoring is not active\n");
        if (lock_fd >= 0) {
            release_process_lock(lock_fd);
        }
        return;
    }

    int pid = getpid();
    uint64_t pid_key = (uint64_t)pid;  // signal_sent_flag仍使用pid作为key
    uint32_t reset_flag = 0;

    int result = bpf_map_update_elem(map_fd, &pid_key, &reset_flag, BPF_ANY);
    close(map_fd);
    
    /* 释放锁 */
    if (lock_fd >= 0) {
        release_process_lock(lock_fd);
    }
    
    if (result != 0) {
        printf("Warning: Failed to clear signal flag in BPF map: %s\n", strerror(errno));
    } else {
        printf("Signal flag cleared for PID: %d\n", pid);
    }
}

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
        
        /* 清除BPF端的信号发送标志 */
        clear_signal_sent_flag();
        
        lsan_running = 0;
        set_process_lsan_running(LSAN_IDLE);    /* 检测完成后重新启用ebpf检测 */
    }
}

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

/* 清理LSAN信号处理 */
void cleanup_lsan_signal_handler(void) {
    /* 这里就是复位旧的信号集 */
    if (sigaction(LSAN_DETECTION_SIGNAL, &old_sigaction, NULL) == -1) {
        perror("sigaction cleanup");
    }
}

/* 新增：解析 LSAN 日志文件的函数 */
long* parse_lsan_log(const char* log_path) {
    FILE* fp = fopen(log_path, "r");
    if (!fp) {
        printf("Failed to open LSAN log file");
        return NULL; /* 无法打开日志，可能没有泄漏 */
    }

    char line[1024];
    /* 动态分配内存来存储结果 */
    long* leaked_bytes = (long*)malloc(sizeof(long));
    if (!leaked_bytes) {
        printf("Failed to allocate memory for leaked_bytes\n");
        fclose(fp);
        return NULL;
    }
    
    *leaked_bytes = 0;  /* 初始化为0 */

    /* 示例解析逻辑：查找 "SUMMARY: LeakSanitizer: X byte(s) leaked in Y allocation(s)." */
    int found = 0;
    while (fgets(line, sizeof(line), fp)) {
        printf("%s", line); /* 调试输出（去掉额外的换行符）*/
        if (strstr(line, "SUMMARY: LeakSanitizer:")) {
            /* 使用临时变量解析，然后赋值给指针指向的内存 */
            long temp_bytes = 0;
            if (sscanf(line, "SUMMARY: LeakSanitizer: %ld byte(s) leaked", &temp_bytes) == 1) {
                *leaked_bytes = temp_bytes;
                found = 1; /* 标记已找到泄漏信息 */
                break;  /* 找到后立即退出循环 */
            }
        }
    }
    if (!found) {
        printf("LSAN log does not contain leak information.\n");
        *leaked_bytes = -1;
    }

    fclose(fp);
    return leaked_bytes;
}

/* 写入泄漏信息到BPF map */
void write_leak_bytes_to_bpf_map(long leak_bytes) {
    /* 获取锁以防止竞态条件 */
    int lock_fd = acquire_process_lock();
    if (lock_fd < 0) {
        fprintf(stderr, "Failed to acquire process lock for LSAN output, continuing without lock\n");
        /* 不返回错误，继续尝试写入 BPF map */
    }
    
    /* 获取分配时间时间戳 */
    pid_t pid = getpid();
    pid_t tid = syscall(SYS_gettid);
    u64 pid_tgid = ((uint64_t)pid << 32) | (uint32_t)tid;
    
    /* 打开lsan_processing_event BPF map */
    int lsan_processing_event_map_fd = bpf_obj_get("/sys/fs/bpf/lsan_processing_event");
    if (lsan_processing_event_map_fd < 0) {
        printf("Warning: Failed to open lsan_processing_event map: %s\n", strerror(errno));
        printf("This may be normal if BPF monitoring is not active\n");
        if (lock_fd >= 0) {
            release_process_lock(lock_fd);
        }
        return;
    }
    
    struct alloc_ctx ctx_data;
    int lookup_result = bpf_map_lookup_elem(lsan_processing_event_map_fd, &pid_tgid, &ctx_data);
    if (lookup_result != 0) {
        printf("Warning: Failed to lookup allocation context: %s\n", strerror(errno));
        close(lsan_processing_event_map_fd);
        if (lock_fd >= 0) {
            release_process_lock(lock_fd);
        }
        return;
    }

    u64 alloc_timestamp = ctx_data.timestamp;
    printf("Writing LSAN result for PID %d, leak_bytes: %ld, timestamp: %lu\n", pid, leak_bytes, alloc_timestamp);
    close(lsan_processing_event_map_fd);
    
    /* 获取进程信息以计算epoch */
    u64 current_timestamp = get_monotonic_ns();
    long lsan_check_epoch = 0;  // 默认epoch
    
    /* 打开target_processes BPF map获取进程启动时间 */
    int target_processes_map_fd = bpf_obj_get("/sys/fs/bpf/target_processes");
    if (target_processes_map_fd >= 0) {
        u64 pid_key = (u64)pid;
        struct process_info proc_info;
        int proc_lookup_result = bpf_map_lookup_elem(target_processes_map_fd, &pid_key, &proc_info);
        if (proc_lookup_result == 0) {
            /* 计算epoch */
            lsan_check_epoch = calculate_lsan_check_epoch(current_timestamp, proc_info.start_timestamp);
            printf("Process start_timestamp: %lu, current: %lu, calculated epoch: %ld\n", 
                   proc_info.start_timestamp, current_timestamp, lsan_check_epoch);
        } else {
            printf("Warning: Failed to lookup process info for epoch calculation: %s\n", strerror(errno));
        }
        close(target_processes_map_fd);
    } else {
        printf("Warning: Failed to open target_processes map for epoch calculation: %s\n", strerror(errno));
    }
    
    /* 打开lsan_output BPF map */
    int lsan_output_map_fd = bpf_obj_get("/sys/fs/bpf/lsan_output");
    if (lsan_output_map_fd < 0) {
        printf("Warning: Failed to open lsan_output map: %s\n", strerror(errno));
        printf("This may be normal if BPF monitoring is not active\n");
        if (lock_fd >= 0) {
            release_process_lock(lock_fd);
        }
        return;
    }

    /* 创建LSAN结果结构 */
    struct lsan_result result = {
        .pid = (uint32_t)pid,
        .processed = 0,  /* 标记为未处理 */
        .leak_bytes = (uint64_t)leak_bytes,
        .lsan_check_epoch = lsan_check_epoch  /* 使用计算出的LSAN检查epoch */
    };

    int ret = bpf_map_update_elem(lsan_output_map_fd, &alloc_timestamp, &result, BPF_ANY);
    close(lsan_output_map_fd);
    
    /* 释放锁 */
    if (lock_fd >= 0) {
        release_process_lock(lock_fd);
    }
    
    if (ret != 0) {
        printf("Warning: Failed to update lsan_output map: %s\n", strerror(errno));
        printf("LSAN result noted (BPF update failed): PID=%d, leak_bytes=%ld, epoch=%ld\n", pid, leak_bytes, lsan_check_epoch);
    } else {
        printf("LSAN result written to BPF map: PID=%d, leak_bytes=%ld, timestamp=%lu, epoch=%ld\n", 
               pid, leak_bytes, alloc_timestamp, lsan_check_epoch);
    }
}

/* 执行LSAN检测 */
void perform_lsan_detection(void) {
    printf("Performing LSAN detection for PID %d\n", getpid());

    /* 1. 保存原始的 stderr */
    int original_stderr = dup(STDERR_FILENO);
    if (original_stderr == -1) {
        perror("dup");
        return;
    }

    /* 2. 创建一个临时文件来捕获输出 */
    char lsan_log_path[] = "/tmp/lsan_output_XXXXXX";
    int tmp_fd = mkstemp(lsan_log_path);
    if (tmp_fd == -1) {
        perror("mkstemp");
        close(original_stderr);
        return;
    }

    /* 3. 将 stderr 重定向到临时文件 */
    if (dup2(tmp_fd, STDERR_FILENO) == -1) {
        perror("dup2");
        close(tmp_fd);
        close(original_stderr);
        return;
    }
    close(tmp_fd); /* dup2 创建了副本，可以关闭原始的 */

    /* 4. 调用 LSAN 检测 */
    call_lsan_leak_check();

    /* 5. 恢复原始的 stderr */
    fflush(stderr); /* 确保所有缓冲都写入文件 */
    if (dup2(original_stderr, STDERR_FILENO) == -1) {
        perror("dup2 restore");
    }
    close(original_stderr);

    /* 6. 从临时文件中读取并解析泄漏率 */
    long* leak_bytes = parse_lsan_log(lsan_log_path);

    /* 7. 清理临时文件 */
    unlink(lsan_log_path);

    /* 8. 写入你自己的日志 */
    if (leak_bytes == NULL) {
        printf("Failed to open LSAN log path\n");
    } else if (*leak_bytes >= 0) {
        printf("LSAN detection completed, leak_bytes: %ld\n", *leak_bytes);
        write_leak_bytes_to_bpf_map(*leak_bytes);  /* 写入BPF map */
        free(leak_bytes);
    } else if (*leak_bytes == -1) {
        printf("LSAN log does not contain leak information.\n");
        free(leak_bytes);
    }
}

/* 调用LSAN泄漏检测 */
int call_lsan_leak_check(void) {
#if HAS_LSAN
    printf("Calling __lsan_do_leak_check() for PID %d\n", getpid());
    __lsan_do_recoverable_leak_check();
    return 1;
#else
    printf("LSAN not available, skipping leak check for PID %d\n", getpid());
    /* 不调用__lsan_do_leak_check */
    return 0;
#endif
}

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

/* 计算LSAN检查epoch - 基于进程启动时间和当前时间的差值除以CHECK_CIRCLE */
long calculate_lsan_check_epoch(u64 current_timestamp, u64 process_start_timestamp) {
    if (current_timestamp < process_start_timestamp) {
        fprintf(stderr, "Warning: Current timestamp (%lu) is less than process start timestamp (%lu)\n", 
                current_timestamp, process_start_timestamp);
        return 0;
    }
    
    u64 elapsed_ns = current_timestamp - process_start_timestamp;
    long epoch = (long)(elapsed_ns / CHECK_CIRCLE);
    
    printf("LSAN epoch calculation: elapsed_ns=%lu, CHECK_CIRCLE=%d, epoch=%ld\n", 
           elapsed_ns, CHECK_CIRCLE, epoch);
    
    return epoch;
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
    char comm[256];

    /* Get current process name */
    FILE *comm_file = fopen("/proc/self/comm", "r");
    if (comm_file) {
        if (fgets(comm, sizeof(comm), comm_file) != NULL) {
            /* Remove trailing newline if present */
            size_t len = strlen(comm);
            if (len > 0 && comm[len-1] == '\n') {
                comm[len-1] = '\0';
            }
        } else {
            strcpy(comm, "unknown");
        }
        fclose(comm_file);
    } else {
        strcpy(comm, "unknown");
    }

    struct process_info process_i = {
        .pid = (u64) pid,
        .start_timestamp = (u64) get_monotonic_ns(),
        .is_end = 0  /* 初始化为未结束状态 */
    };
    
    /* Copy process name to the comm field */
    strncpy(process_i.comm, comm, sizeof(process_i.comm) - 1);
    process_i.comm[sizeof(process_i.comm) - 1] = '\0'; /* Ensure null termination */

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
