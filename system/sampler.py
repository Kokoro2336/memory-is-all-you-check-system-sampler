from bcc import BPF
import os
import sys
import time
from datetime import datetime
import threading

stop_signal = threading.Event()
bpf_lock = threading.Lock()

# polling the fifo to manage target processes:
def polling_fifo(bpf):
    fifo_path = "/tmp/new_added_list_fifo"
    if not os.path.exists(fifo_path):
        os.mkfifo(fifo_path)

    while not stop_signal.is_set():
        new_added_list = []
        with open(fifo_path, "ra") as fifo:
            lines = fifo.readlines()
            for line in lines:
                line = fifo.readline().strip()
                if line:
                    properties = line.split(' ')
                    try:
                        if properties[1] == "0":
                            # get the PID from the FIFO
                            pid = int(properties[0])

                            with bpf_lock:
                                # Store the target process PID in BPF array
                                bpf["target_process"].append(pid)

                            print(f"Target process PID {pid} added for monitoring.")
                            # set connect_success as value 1, and write back to FIFO
                            properties[1] = "1"

                        # send back message to FIFO.even if the processes is added before, we should write back.
                        message = ' '.join(properties) + '\n'
                        new_added_list.append(message)

                    except ValueError:
                        print(f"Invalid PID received: {line}")
            
            # send back new added processes to FIFO
            for message in new_added_list:
                fifo.write(message)

        # sleep for 1s before polling again
        time.sleep(1)

    exit(0)

    

# trace the allocation events
def trace_alloc_events(bpf):
    try:
        print("Start tracing and analyzing allocation events...\n")
        printed_alloc_events_keys = []

        # main loop, print the tracing info and analyze the allocation events
        while not stop_signal.is_set():
            with bpf_lock:
                alloc_events = bpf.get_table("alloc_events")
                for key, alloc_data in alloc_events.items():
                    if key not in printed_alloc_events_keys:
                        print(f"PID: {alloc_data.pid}, Type: {alloc_data.alloc_type}, Size: {alloc_data.size}, Address: {alloc_data.addr}")
                        printed_alloc_events_keys.append(key)

                # TODO: machine learning analysis, maybe another new thread

        # store the allocation events and the analysis results in a file
        print("Stop tracing! Collecting data...\n")
        with bpf_lock:
            # get trace table
            alloc_events = bpf.get_table("alloc_events")

            path = os.path.dirname(os.path.abspath(__file__)) + "/log/"
            filename = "alloc_events_" + datetime.now().strftime("%Y-%m-%d_%H-%M-%S") + ".txt"
            with open(path + filename, "w") as f:
                for alloc_data in alloc_events.values():
                    f.write(f"PID: {alloc_data.pid}, Process Name:{alloc_data.comm}, Timestamp: {alloc_data.timestamp}, Type: {alloc_data.alloc_type}, Size: {alloc_data.size}, Address: {alloc_data.addr}, GFP Flags: {alloc_data.gfp_flags}\n")

        print(f"Data collected and saved to {filename}\n")

    except Exception as e:
        print(f"Error: {e}")
        exit(0)

if __name__ == "__main__":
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

    # create threads for polling and tracing
    t1 = threading.Thread(target=polling_fifo, args=(bpf,))
    t2 = threading.Thread(target=trace_alloc_events, args=(bpf,))

    try:
        # start the threads
        t1.start()
        t2.start()

        while True:
            time.sleep(1)

    except KeyboardInterrupt:
        # set the stop signal to terminate the threads
        stop_signal.set()
        print("Stopping tracing...")

        # wait for the threads to finish
        t1.join()
        t2.join()
        print("Tracing terminated.")