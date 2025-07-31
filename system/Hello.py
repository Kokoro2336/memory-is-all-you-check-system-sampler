from bcc import BPF
import os

prog = """
TRACEPOINT_PROBE(syscalls, sys_enter_clone) {
    int pid = bpf_get_current_pid_tgid() >> 32;
    bpf_trace_printk("Pid %d call clone()\\n", pid);
    return 0;
}
"""

bpf = BPF(text=prog)

trace_pipe = "/sys/kernel/debug/tracing/trace_pipe"
output_file = "trace_output.txt"

try:
    with open(trace_pipe, "r") as pipe, open(output_file, "w") as out:
        print("Tracing... Press Ctrl+C to stop.")
        while True:
            line = pipe.readline()
            if not line:
                continue
            # 只保存bpf_trace_printk输出内容
            if "Pid " in line and "call clone()" in line:
                print(line.strip())
                out.write(line)
                out.flush()
except KeyboardInterrupt:
    print("\nStop Tracing!")
except Exception as e:
    print(f"Error: {e}")