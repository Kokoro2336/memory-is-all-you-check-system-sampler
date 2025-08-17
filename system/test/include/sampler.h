#ifndef SAMPLER_H
#define SAMPLER_H

/*
 * ============================================================================
 * Public API for Instrumented Programs (e.g., SPEC CPU2006)
 * ============================================================================
 * This is the part that will be included by the benchmark code.
 * It is minimal and has NO dependencies on other system headers to avoid
 * compilation conflicts.
 */

#ifndef _BPF_SAMPLER_INTERNAL_

#include <stdio.h> /* For fprintf */
#include <unistd.h> /* For getpid() */
#include <fcntl.h>
#include <sys/stat.h>
#include <bpf/bpf.h>
#include <bpf/libbpf.h>
#include <linux/types.h>
#include <errno.h>
#include <stdlib.h>
#include <sys/file.h>
#include <signal.h>
#include <string.h>

#ifdef __cplusplus
extern "C" {
#endif

#define CHECK_CIRCLE 10000000
# define LSAN_RUNNING 1
# define LSAN_IDLE 0
/* 
 * Declaration of the initialization function. The implementation will be in a 
 * separate .c/.cpp file and linked with the final executable.
 */
int set_target_process(void);

/* 
 * Declaration of the signal handling setup function
 */
void setup_lsan_signal_handler(void);
void auto_lsan_check(void);

typedef unsigned long int u64;
typedef unsigned int u32;
extern struct sigaction old_sigaction;
extern volatile sig_atomic_t lsan_running;

struct alloc_ctx {
    void* prev_ptr;     /* 上一个分配的指针 (用于 realloc) */
    size_t size;        /* 存储 malloc 的 size 参数 */
    u64 timestamp;      /* 入口时间戳 */
};

#ifdef __cplusplus
}
#endif

/* 
 * The macro to be injected into the main function of the target programs.
 */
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

/** define attribute constructor */
void init_component() __attribute__((constructor));

#endif /* _BPF_SAMPLER_INTERNAL_ */


/*
 * ============================================================================
 * Internal Definitions for the Sampler Library
 * ============================================================================
 * This part is only used when compiling the sampler's own source code.
 * It is guarded by _BPF_SAMPLER_INTERNAL_, which should be defined in the build flags
 * for the sampler library.
 */

#ifdef _BPF_SAMPLER_INTERNAL_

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

/* 添加LSAN相关头文件 */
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

/* 如果没有LSAN，定义弱符号函数 */
#if !HAS_LSAN
    void __lsan_do_leak_check(void) __attribute__((weak));
#endif

/* LSAN detection signal (SIGRTMIN+1 = 35) */
#define LSAN_DETECTION_SIGNAL (SIGRTMIN+1)
#define CHECK_CIRCLE 10000000

typedef unsigned long int u64;
typedef unsigned int u32;

# define LSAN_RUNNING 1
# define LSAN_IDLE 0

struct process_info {
    u64 pid;
    u64 start_timestamp;
    char comm[256]; /* 进程名称 */
    int is_end; /* 是否结束 */
};

struct alloc_ctx {
    void* prev_ptr;     /* 上一个分配的指针 (用于 realloc) */
    size_t size;        /* 存储 malloc 的 size 参数 */
    u64 timestamp;      /* 入口时间戳 */
};

struct lsan_result {
    u32 pid;
    u32 processed;  /* 0: 未处理, 1: 已处理 */
    u64 leak_bytes;
    long lsan_check_epoch;     /* LSAN检查ID，用于标识LSAN检查事件，传递给signal handler */
};

/* 信号处理相关的全局变量 */
extern struct sigaction old_sigaction;
extern volatile sig_atomic_t lsan_running;

/* Function declarations */
uint64_t get_monotonic_ns(void);
long calculate_lsan_check_epoch(u64 current_timestamp, u64 process_start_timestamp);
int set_target_process(void);
int set_process_lsan_running(int state);
int set_process_terminated(void);
int acquire_process_lock(void);
void release_process_lock(int lock_fd);

/* LSAN信号处理函数声明 */
void lsan_signal_handler(int sig, siginfo_t *info, void *context);
void setup_lsan_signal_handler(void);
void cleanup_lsan_signal_handler(void);
void perform_lsan_detection(void);
int call_lsan_leak_check(void);
double calculate_leak_rate_from_lsan_output(void);
void write_leak_rate_to_log(double leak_rate);
void auto_lsan_check(void);

#endif /* _BPF_SAMPLER_INTERNAL_ */

#endif /* SAMPLER_H */
