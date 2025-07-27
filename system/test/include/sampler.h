#ifndef SAMPLER_H
#define SAMPLER_H

#define _GNU_SOURCE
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
#include <sys/file.h>
#include <signal.h>

// 添加LSAN相关头文件
#ifdef __has_include
    #if __has_include(<sanitizer/lsan_interface.h>)
        #include <sanitizer/lsan_interface.h>
        #define HAS_LSAN 1
    #else
        #define HAS_LSAN 0
    #endif
#else
    #define HAS_LSAN 0
#endif

// 如果没有LSAN，定义弱符号函数
#if !HAS_LSAN
    void __lsan_do_leak_check(void) __attribute__((weak));
#endif

// LSAN detection signal (SIGRTMIN+1 = 35)
#define LSAN_DETECTION_SIGNAL (SIGRTMIN+1)

#ifdef __cplusplus
extern "C" {
#endif

typedef unsigned long int u64;
typedef unsigned int u32;

# define LSAN_RUNNING 1
# define LSAN_IDLE 0

struct process_info {
    u64 pid;
    u64 start_timestamp;
    u32 lsan_running; // 是否正在运行LSAN检测
};

struct alloc_ctx {
    void* prev_ptr;     // 上一个分配的指针 (用于 realloc)
    size_t size;        // 存储 malloc 的 size 参数
    u64 timestamp;      // 入口时间戳
};

struct lsan_result {
    u32 pid;
    u32 processed;  // 0: 未处理, 1: 已处理
    u64 leak_bytes;
};

// 信号处理相关的全局变量
extern struct sigaction old_sigaction;
extern volatile sig_atomic_t lsan_running;

/* Function declarations */
uint64_t get_monotonic_ns(void);
int set_target_process(void);
int set_process_lsan_running(int state);
int set_process_terminated(void);
int acquire_process_lock(void);
void release_process_lock(int lock_fd);

// LSAN信号处理函数声明
void lsan_signal_handler(int sig, siginfo_t *info, void *context);
void setup_lsan_signal_handler(void);
void cleanup_lsan_signal_handler(void);
void perform_lsan_detection(void);
int call_lsan_leak_check(void);
double calculate_leak_rate_from_lsan_output(void);
void write_leak_rate_to_log(double leak_rate);

#define INJECTED_CODE   /* Set up LSAN signal handler and environment */ \
                        setup_lsan_signal_handler(); \
                        setenv("LSAN_OPTIONS", "detect_leaks=1:print_stats=1:verbosity=1:log_path=./system/lsan_log/lsan", 1); \
                        setenv("ASAN_OPTIONS", "detect_leaks=1:halt_on_error=0:abort_on_error=0", 1); \
                        printf("LSAN signal handler setup successfully for PID %d\n", getpid()); \
                        /* Set the current process as the target process for sampling */ \
                        if (set_target_process() != 0) {    \
                            fprintf(stderr, "Failed to set the target process.\n");  \
                            return 1;   \
                        }   \

#ifdef __cplusplus
}
#endif

#endif /* SAMPLER_H */
