#!/usr/bin/env python3
import argparse
import subprocess
import os
import csv
import re
import sys
import time
import shutil
import itertools
import concurrent.futures
import random

# --- 配置区域 ---
# 请根据您的项目结构和环境进行调整
CONFIG = {
    "C_GENERATOR_SCRIPT": "CGener.py",
    "MIAYC_EXECUTABLE": "../../miayc",
    "MIAYC_OLD_EXE": "../../miayc_origin",
    "DEFAULT_RESULTS_CSV": "full_benchmark_results.csv",
    "TEMP_DIR": "temp_benchmarks",
    "SEED_LOG_FILE": "benchmark_seeds.json",  # 新增
}

# 脚本支持的所有可配置参数及其默认值
DEFAULT_PARAMS = {
    "num_functions": 100,
    "workload_per_func": 5,
    "branch_depth": 2,
    "num_aliases": 3,
}


def parse_time_output(stderr_str):
    """从 /usr/bin/time -v 的输出中解析CPU时间和内存(KB)"""
    cpu_time_match = re.search(r"User time \(seconds\): ([\d\.]+)", stderr_str)
    max_mem_match = re.search(
        r"Maximum resident set size \(kbytes\): (\d+)", stderr_str
    )

    cpu_time = cpu_time_match.group(1) if cpu_time_match else "0.0"
    max_mem_kb = max_mem_match.group(1) if max_mem_match else "0"

    return float(cpu_time), int(max_mem_kb)


def run_analysis(c_file_path, num_runs):
    """对单个C文件运行所有分析器n次并返回性能结果"""
    results = []
    ll_file_path = c_file_path.replace(".c", ".ll")

    try:
        subprocess.run(
            [
                "clang",
                "-O0",
                "-g",
                "-emit-llvm",
                "-S",
                c_file_path,
                "-o",
                ll_file_path,
                "-Wno-everything",
            ],
            check=True,
            capture_output=True,
            text=True,
        )
    except subprocess.CalledProcessError as e:
        print(f"  [ERROR] Failed to compile {c_file_path} to LLVM IR: {e.stderr}")
        return []

    tools = ["MIAYC", "MIAYC_OLD", "Cppcheck", "CSA"]
    for tool in tools:
        for i in range(num_runs):
            run_index = i + 1
            print(
                f"    - Running {tool} (Run {run_index}/{num_runs})...",
                end="",
                flush=True,
            )
            start_time = time.time()

            cmd = []
            try:
                if tool == "MIAYC":
                    cmd = [
                        "/usr/bin/time",
                        "-v",
                        CONFIG["MIAYC_EXECUTABLE"],
                        "-e",
                        "HeapOverflow",
                        ll_file_path,
                    ]
                    proc = subprocess.run(
                        cmd, capture_output=True, text=True, timeout=300
                    )
                    cpu_time, max_mem_kb = parse_time_output(proc.stderr)
                if tool == "MIAYC_OLD":
                    cmd = [
                        "/usr/bin/time",
                        "-v",
                        CONFIG["MIAYC_OLD_EXE"],
                        "-e",
                        "HeapOverflow",
                        ll_file_path,
                    ]
                    proc = subprocess.run(
                        cmd, capture_output=True, text=True, timeout=300
                    )
                    cpu_time, max_mem_kb = parse_time_output(proc.stderr)
                elif tool == "Cppcheck":
                    cmd = [
                        "/usr/bin/time",
                        "-v",
                        "cppcheck",
                        "--enable=all",
                        "--inconclusive",
                        c_file_path,
                    ]
                    proc = subprocess.run(
                        cmd, capture_output=True, text=True, timeout=300
                    )
                    cpu_time, max_mem_kb = parse_time_output(proc.stderr)
                elif tool == "CSA":
                    cmd = [
                        "/usr/bin/time",
                        "-v",
                        "scan-build",
                        "-enable-checker",
                        "alpha.security,security",
                        "clang",
                        "-O0",
                        "-g",
                        c_file_path,
                        "-o",
                        "/dev/null",
                    ]
                    proc = subprocess.run(
                        cmd, capture_output=True, text=True, timeout=300
                    )
                    cpu_time, max_mem_kb = parse_time_output(proc.stderr)

                results.append(
                    {
                        "Run": run_index,
                        "Tool": tool,
                        "CPUTime_s": cpu_time,
                        "MaxMemory_KB": max_mem_kb,
                    }
                )
                end_time = time.time()
                print(f" done in {end_time - start_time:.2f}s")
            except subprocess.TimeoutExpired:
                print(" TIMEOUT!")
                results.append(
                    {
                        "Run": run_index,
                        "Tool": tool,
                        "CPUTime_s": -1,
                        "MaxMemory_KB": -1,
                    }
                )
            except Exception as e:
                print(f" FAILED! Command: {' '.join(cmd)}. Error: {e}")
                results.append(
                    {
                        "Run": run_index,
                        "Tool": tool,
                        "CPUTime_s": -1,
                        "MaxMemory_KB": -1,
                    }
                )
    return results


def process_combination(combo_index, current_params, num_runs, base_seed):
    """
    处理单个参数组合：生成代码、运行分析并返回结果。
    此函数设计为在单独的线程中运行。
    """
    # 为每个组合生成确定性种子
    random.seed(base_seed)
    for _ in range(combo_index + 1):
        combo_seed = random.randint(1, 2**31 - 1)

    print(
        f"[Worker] Processing combination {combo_index+1}: {current_params} (seed: {combo_seed})"
    )

    c_file = os.path.join(CONFIG["TEMP_DIR"], f"bench_combo_{combo_index}.c")

    # 在生成命令中添加种子参数
    gen_cmd = [
        sys.executable,
        CONFIG["C_GENERATOR_SCRIPT"],
        "-o",
        c_file,
        "--seed",
        str(combo_seed),
    ]
    for p, v in current_params.items():
        gen_cmd.extend([f"--{p.replace('_', '-')}", str(v)])

    subprocess.run(gen_cmd, check=True, capture_output=True)

    with open(c_file, "r") as f:
        file_lines = len(f.readlines())

    analysis_results = run_analysis(c_file, num_runs)

    rows_to_write = []
    for res in analysis_results:
        row_data = current_params.copy()
        row_data.update(
            {
                "Run": res["Run"],
                "FileLines": file_lines,
                "Tool": res["Tool"],
                "CPUTime_s": res["CPUTime_s"],
                "MaxMemory_MB": (
                    round(res["MaxMemory_KB"] / 1024, 2)
                    if res["MaxMemory_KB"] > 0
                    else 0.0
                ),
                "ComboSeed": combo_seed,  # 新增：记录组合种子
            }
        )
        rows_to_write.append(row_data)

    print(f"[Worker] Finished combination {combo_index+1}")
    return rows_to_write


def main():
    parser = argparse.ArgumentParser(
        description="A flexible, multi-threaded benchmark runner for static analysis tools.",
        formatter_class=argparse.RawTextHelpFormatter,
    )
    parser.add_argument(
        "-o",
        "--output",
        default=CONFIG["DEFAULT_RESULTS_CSV"],
        help=f"Output CSV file name (default: {CONFIG['DEFAULT_RESULTS_CSV']})",
    )
    parser.add_argument(
        "--num-runs",
        type=int,
        default=1,
        help="Number of times to run each tool per test case.",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=4,
        help="Number of parallel worker threads to use.",
    )

    # 新增种子参数
    parser.add_argument(
        "--base-seed",
        type=int,
        default=None,
        help="Base seed for reproducible benchmark generation. If not specified, uses current time.",
    )
    parser.add_argument(
        "--print-seed", action="store_true", help="Print the seed being used."
    )

    for param, default_val in DEFAULT_PARAMS.items():
        param_hyphen = param.replace("_", "-")
        parser.add_argument(
            f"--{param_hyphen}",
            type=type(default_val),
            default=default_val,
            help=f"Set a fixed value for {param}. Default: {default_val}",
        )
        parser.add_argument(
            f"--{param_hyphen}-range",
            nargs=3,
            type=int,
            metavar=("S", "T", "P"),
            help=f"Set a range (start, stop, step) for {param}. Overrides the fixed value.",
        )

    args = parser.parse_args()

    # 处理种子
    if args.base_seed is None:
        base_seed = int(time.time())
    else:
        base_seed = args.base_seed

    if args.print_seed:
        print(f"Using base seed: {base_seed}")

    os.makedirs(CONFIG["TEMP_DIR"], exist_ok=True)

    try:
        param_values_to_iterate = {}
        for param in DEFAULT_PARAMS:
            range_arg = getattr(args, f"{param}_range", None)
            if range_arg:
                start, stop, step = range_arg
                param_values_to_iterate[param] = list(range(start, stop + 1, step))
            else:
                param_values_to_iterate[param] = [getattr(args, param)]

        param_keys = param_values_to_iterate.keys()
        all_combinations = list(itertools.product(*param_values_to_iterate.values()))

        print(f"--- Starting Benchmark ---")
        print(f"Total test combinations to run: {len(all_combinations)}")
        print(f"Number of runs per tool per combination: {args.num_runs}")
        print(f"Using {args.workers} parallel workers.")
        print(f"Output file: '{args.output}'")
        if not args.print_seed:
            print(f"Base seed: {base_seed} (use --base-seed {base_seed} to reproduce)")

        # 更新CSV字段，包含种子信息
        fieldnames = [
            "Run",
            "FileLines",
            "Tool",
            "CPUTime_s",
            "MaxMemory_MB",
            "ComboSeed",
        ] + list(DEFAULT_PARAMS.keys())
        with open(args.output, "w", newline="") as csvfile:
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()

            with concurrent.futures.ThreadPoolExecutor(
                max_workers=args.workers
            ) as executor:
                futures = []
                for i, combo in enumerate(all_combinations):
                    current_params = dict(zip(param_keys, combo))
                    # 传递base_seed参数
                    future = executor.submit(
                        process_combination, i, current_params, args.num_runs, base_seed
                    )
                    futures.append(future)

                print("\n[Main] All tasks submitted. Waiting for results...")
                processed_count = 0
                for future in concurrent.futures.as_completed(futures):
                    try:
                        rows = future.result()
                        for row_data in rows:
                            writer.writerow(row_data)
                        csvfile.flush()
                        processed_count += 1
                        print(
                            f"[Main] Processed {processed_count}/{len(all_combinations)} combinations."
                        )
                    except Exception as exc:
                        print(f"[Main] A task generated an exception: {exc}")

        print(f"\n--- Benchmark Finished ---")
        print(f"All results have been saved to '{args.output}'.")

    finally:
        if os.path.exists(CONFIG["TEMP_DIR"]):
            print("\nCleaning up temporary files...")
            shutil.rmtree(CONFIG["TEMP_DIR"])
            print(f"Removed temporary directory: '{CONFIG['TEMP_DIR']}'")


if __name__ == "__main__":
    main()
