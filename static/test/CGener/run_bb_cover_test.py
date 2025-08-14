import subprocess
import re
import os
import csv
import concurrent.futures
from typing import List, Tuple, Optional, Any

# --- 配置 ---
# 可执行文件的前缀和路径
EXECUTABLE_PREFIX = "../../miayc_"
# 测试策略列表
STRATEGIES = ["BFS", "DFS", "MPC"]
# 要测试的step范围和步长
START_STEP = 1000
END_STEP = 10000
STEP_INCREMENT = 1000
# 每个测试配置的运行次数
RUNS_PER_TEST = 4
# 输入的LLVM IR文件
INPUT_FILE = "1.ll"
# 输出结果的CSV文件名
OUTPUT_CSV_FILE = "coverage_and_time_stats.csv"
# 并行执行的最大工作线程数。设置为 None 可使用默认值（通常为 os.cpu_count() * 5）。
# 设置为 os.cpu_count() 也是一个不错的选择。
MAX_WORKERS = 4


def parse_output(output: str) -> Tuple[Optional[int], Optional[float]]:
    """从命令的标准输出和标准错误中解析所需数据"""
    covered_blocks = None

    # 匹配 "Covered Basic block : 4847"
    bb_match = re.search(r"Covered Basic block\s*:\s*(\d+)", output)
    if bb_match:
        covered_blocks = int(bb_match.group(1))

    cpu_time_match = re.search(r"User time \(seconds\): ([\d\.]+)", output)

    cpu_time = cpu_time_match.group(1) if cpu_time_match else "0.0"

    return covered_blocks, float(cpu_time)


def run_single_test(
    task: Tuple[str, int],
) -> Tuple[str, int, Optional[float], Optional[float], Optional[str]]:
    """
    为单个 (strategy, step) 组合运行测试 RUNS_PER_TEST 次并计算平均值。
    此函数将在单独的线程中执行。
    返回 (strategy, step, avg_blocks, avg_time_sec, error_message)
    """
    strategy, step = task
    executable = f"{EXECUTABLE_PREFIX}{strategy}"
    command = f"/usr/bin/time -v {executable} --step {step} {INPUT_FILE}"

    total_blocks = 0
    total_time_sec = 0.0
    successful_runs = 0
    errors = []

    print(f"[STARTING] {strategy} with step {step} (running {RUNS_PER_TEST} times)")

    for i in range(RUNS_PER_TEST):
        try:
            process = subprocess.run(
                command, shell=True, capture_output=True, text=True, check=False
            )

            full_output = process.stdout + process.stderr
            blocks, time_sec = parse_output(full_output)

            if blocks is None or time_sec is None:
                errors.append(
                    f"Run {i+1} failed to parse output.\nSTDOUT:\n{process.stdout}\nSTDERR:\n{process.stderr}"
                )
                continue

            total_blocks += blocks
            total_time_sec += time_sec
            successful_runs += 1

        except Exception as e:
            errors.append(f"Run {i+1} caused an exception: {e}")

    if successful_runs == 0:
        error_msg = f"All {RUNS_PER_TEST} runs failed. Last error: {errors[-1] if errors else 'N/A'}"
        return strategy, step, None, None, error_msg

    avg_blocks = total_blocks / successful_runs
    avg_time_sec = total_time_sec / successful_runs

    # 如果有部分运行失败，也附加一个警告
    warning = ""
    if successful_runs < RUNS_PER_TEST:
        warning = f" ({successful_runs}/{RUNS_PER_TEST} runs succeeded)"

    return strategy, step, avg_blocks, avg_time_sec, warning if warning else None


def run_all_tests() -> Tuple[List[str], List[List[Any]]]:
    """使用线程池并行执行所有测试并收集结果"""
    header = [
        "Strategy",
        "Step",
        "Avg Covered Basic Blocks",
        "Avg Elapsed Time (s)",
    ]
    results = []

    print("Starting performance and coverage test...")
    print(f"Each test configuration will be run {RUNS_PER_TEST} times.")
    print(f"Using up to {MAX_WORKERS or 'default'} worker threads.")
    print("-" * 60)

    # 创建所有要运行的任务
    tasks = []
    steps_to_run = range(START_STEP, END_STEP + 1, STEP_INCREMENT)
    for strategy in STRATEGIES:
        executable = f"{EXECUTABLE_PREFIX}{strategy}"
        if not os.path.exists(executable):
            print(
                f"Warning: Executable not found at '{executable}', skipping strategy '{strategy}'."
            )
            continue
        for step in steps_to_run:
            tasks.append((strategy, step))

    # 使用线程池执行任务
    with concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        # 使用 future.result() 来处理每个完成的任务
        future_to_task = {
            executor.submit(run_single_test, task): task for task in tasks
        }
        for future in concurrent.futures.as_completed(future_to_task):
            strategy, step, avg_blocks, avg_time, error_or_warning = future.result()
            if avg_blocks is None:  # 表示发生了严重错误
                print(
                    f"[FAILED]   {strategy} with step {step}. Reason: {error_or_warning}"
                )
            else:
                status = "[FINISHED]"
                if error_or_warning:  # 附加警告信息
                    status = f"[WARNING] "
                print(
                    f"{status} {strategy} with step {step} -> Avg Blocks: {avg_blocks:.2f}, Avg Time: {avg_time:.2f}s {error_or_warning or ''}"
                )
                results.append([strategy, step, avg_blocks, avg_time])

    # 按策略和步数排序结果，以便报告更清晰
    results.sort(key=lambda x: (x[0], x[1]))
    return header, results


def save_results_to_csv(header: List[str], data: List[List[Any]], filename: str):
    """将结果保存到CSV文件"""
    try:
        with open(filename, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(header)
            # 格式化浮点数以获得更清晰的CSV输出
            formatted_data = [
                [
                    row[0],
                    row[1],
                    f"{row[2]:.2f}",
                    f"{row[3]:.2f}",
                ]
                for row in data
            ]
            writer.writerows(formatted_data)
        print(f"\nResults successfully saved to {filename}")
    except IOError as e:
        print(f"\nError saving results to {filename}: {e}")


if __name__ == "__main__":
    if not os.path.exists(INPUT_FILE):
        print(f"Error: Input file '{INPUT_FILE}' not found in the current directory.")
    else:
        test_header, test_results = run_all_tests()

        if test_results:
            print("\n--- Summary ---")
            print(
                f"{test_header[0]:<10} | {test_header[1]:<10} | {test_header[2]:<25} | {test_header[3]:<22}"
            )
            print("-" * 80)
            for row in test_results:
                print(
                    f"{row[0]:<10} | {row[1]:<10} | {row[2]:<25.2f} | {row[3]:<22.2f}"
                )

            save_results_to_csv(test_header, test_results, OUTPUT_CSV_FILE)
        else:
            print("\nNo results were collected. Please check for errors above.")
