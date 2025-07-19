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
#include <sys/file.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef unsigned long int u64;

struct process_info {
    u64 pid;
    u64 start_timestamp;
    int is_end;
};

/* Function declarations */
uint64_t get_monotonic_ns(void);
int set_target_process(void);
int set_process_terminated(void);
int acquire_process_lock(void);
void release_process_lock(int lock_fd);

#define INJECTED_CODE   /* Set the current process as the target process for sampling */ \
                        if (set_target_process() != 0) {    \
                            fprintf(stderr, "Failed to set the target process.\n");  \
                            return 1;   \
                        }   \

#ifdef __cplusplus
}
#endif

#endif /* SAMPLER_H */
