from bcc import BPF
import os
import time
from datetime import datetime

bpf = BPF(src_file="sampler.bpf.c")

# attach probes for alloc and free functions
## attach alloc functions
bpf.attach_kprobe(event="__kmalloc", fn_name="kalloc_ret")
bpf.attach_kprobe(event="kmem_cache_alloc", fn_name="kalloc_ret")
bpf.attach_kprobe(event="alloc_pages", fn_name="alloc_pages_ret")
bpf.attach_kprobe(event="__vmalloc", fn_name="vmalloc_ret")

## attach free functions
bpf.attach_kprobe(event="kfree", fn_name="free_enter")
bpf.attach_kprobe(event="__free_pages", fn_name="free_enter")
bpf.attach_kprobe(event="vfree", fn_name="free_enter")

try:
    print("Tracing... Press Ctrl+C to stop tracing and start analyzing.")
    printed_alloc_events_keys = []

    while True:
        alloc_events = bpf.get_table("alloc_events")
        for key, alloc_data in alloc_events.items():
            if key not in printed_alloc_events_keys:
                print(f"PID: {alloc_data.pid}, Size: {alloc_data.size}, Address: {alloc_data.addr}")
                printed_alloc_events_keys.append(key)

except KeyboardInterrupt:
    try:
        print("Stop tracing! Collecting data...\n")
        # get trace table
        alloc_events = bpf.get_table("alloc_events")

        time = time.time()
        path = os.path.dirname(os.path.abspath(__file__)) + "/log/"
        filename = "alloc_events_" + datetime.now().strftime("%Y-%m-%d_%H-%M-%S") + ".txt"
        with open(path + filename, "w") as f:
            for alloc_data in alloc_events.values():
                f.write(f"PID: {alloc_data.pid}, Process Name:{alloc_data.comm}, Timestamp: {alloc_data.timestamp}, Size: {alloc_data.size}, Address: {alloc_data.addr}, GFP Flags: {alloc_data.gfp_flags}\n")

        print(f"Data collected and saved to {filename}\n")
        print("Starting analysis...\n")

        # TODO: machine learning analysis or other analysis methods can be added here

    except KeyboardInterrupt:
        exit()

except Exception as e:
    print(f"Error: {e}")