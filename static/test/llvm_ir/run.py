#!/usr/bin/env python3
# filepath: /home/qiuy/2025OS-proj248/static/test/llvm_ir/run.py

import os
import subprocess
import time
import argparse
import csv
import statistics
from pathlib import Path
from typing import Dict, List, Tuple, Optional

# 配置
DEFAULT_ITERATIONS = 3  # 每个测试运行几次以获得平均值
DEFAULT_TIMEOUT = 600  # 每个测试最长运行10分钟


def run_command(
    command: List[str],
    timeout: int = DEFAULT_TIMEOUT,
    stdout_file: Optional[Path] = None,
    stderr_file: Optional[Path] = None,
) -> Tuple[bool, float]:
    """
    运行命令并计时，返回(成功状态, 运行时间)
    可选择将stdout和stderr重定向到文件
    """
    print(f"Running: {' '.join(command)}")

    # 准备输出重定向
    stdout_redirect = None if stdout_file is None else open(stdout_file, "w")
    stderr_redirect = None if stderr_file is None else open(stderr_file, "w")

    try:
        start_time = time.time()
        subprocess.run(
            command,
            stdout=stdout_redirect,
            stderr=stderr_redirect,
            check=True,
            timeout=timeout,
        )
        end_time = time.time()
        elapsed = end_time - start_time
        print(f"✓ Completed in {elapsed:.2f} seconds")
        return True, elapsed
    except subprocess.CalledProcessError as e:
        print(f"✗ Command failed with exit code {e.returncode}")
        return False, 0
    except subprocess.TimeoutExpired:
        print(f"✗ Command timed out after {timeout} seconds")
        return False, timeout
    finally:
        # 关闭文件句柄
        if stdout_redirect:
            stdout_redirect.close()
        if stderr_redirect:
            stderr_redirect.close()


def run_benchmark(
    executable_path: Path,
    benchmark_name: str,
    version: str,
    args: List[str] = None,
    iterations: int = DEFAULT_ITERATIONS,
    timeout: int = DEFAULT_TIMEOUT,
    output_dir: Optional[Path] = None,
) -> Dict:
    """
    运行基准测试，收集多次运行的时间数据

    参数:
        executable_path: 可执行文件路径
        benchmark_name: 基准测试名称
        version: 版本标识 ('orig', 'asan', 'miayc')
        args: 传递给可执行文件的参数
        iterations: 重复运行次数
        timeout: 单次运行超时时间(秒)
        output_dir: 输出目录，用于保存stdout/stderr

    返回:
        包含时间统计信息的字典
    """
    if not executable_path.exists():
        print(f"Error: Executable not found at {executable_path}")
        return {
            "benchmark": benchmark_name,
            "version": version,
            "success": False,
            "error": "Executable not found",
        }

    if args is None:
        args = []

    # 创建输出目录
    if output_dir:
        output_dir.mkdir(parents=True, exist_ok=True)

    times = []
    successful_runs = 0

    print(f"\n{'='*20} Running {benchmark_name} - {version} {'='*20}")
    print(f"Executable: {executable_path}")
    print(f"Arguments: {' '.join(args)}")
    print(f"Iterations: {iterations}")

    for i in range(iterations):
        print(f"\nIteration {i+1}/{iterations}:")

        # 准备输出文件路径
        stdout_file = None
        stderr_file = None
        if output_dir:
            stdout_file = output_dir / f"{benchmark_name}_{version}_run{i+1}.stdout"
            stderr_file = output_dir / f"{benchmark_name}_{version}_run{i+1}.stderr"

        # 运行命令
        cmd = [str(executable_path)] + args
        success, elapsed = run_command(cmd, timeout, stdout_file, stderr_file)

        if success:
            times.append(elapsed)
            successful_runs += 1

    # 统计结果
    result = {
        "benchmark": benchmark_name,
        "version": version,
        "success": successful_runs > 0,
        "successful_runs": successful_runs,
        "total_runs": iterations,
    }

    if successful_runs > 0:
        result.update(
            {
                "min_time": min(times),
                "max_time": max(times),
                "avg_time": statistics.mean(times),
                "all_times": times,
            }
        )

        if successful_runs > 1:
            result["stddev"] = statistics.stdev(times)

    return result


def find_executables(benchmark_dir: Path, benchmark_name: str) -> Dict[str, Path]:
    """
    在给定目录中查找不同版本的可执行文件

    返回:
        包含各版本可执行文件路径的字典
    """
    expected_versions = {
        "orig": [f"{benchmark_name}", f"{benchmark_name}.no-asan.exe"],
        "asan": [f"{benchmark_name}.asan", f"{benchmark_name}.std.exe"],
        "miayc": [f"{benchmark_name}.miayc.exe"],
    }

    found_executables = {}

    for version, possible_names in expected_versions.items():
        for name in possible_names:
            path = benchmark_dir / name
            if path.exists() and os.access(path, os.X_OK):
                found_executables[version] = path
                print(f"Found {version} executable: {path}")
                break

    return found_executables


def main():
    parser = argparse.ArgumentParser(
        description="Run and benchmark SPEC binaries with different instrumentation versions"
    )
    parser.add_argument(
        "benchmark_dir",
        type=Path,
        help="Directory containing the benchmark executables",
    )
    parser.add_argument(
        "benchmark_name",
        type=str,
        help="Name of the benchmark (e.g., 'mcf' for 429.mcf)",
    )
    parser.add_argument(
        "-a",
        "--args",
        type=str,
        default="",
        help="Arguments to pass to the benchmark executable",
    )
    parser.add_argument(
        "-i",
        "--iterations",
        type=int,
        default=DEFAULT_ITERATIONS,
        help=f"Number of iterations to run (default: {DEFAULT_ITERATIONS})",
    )
    parser.add_argument(
        "-t",
        "--timeout",
        type=int,
        default=DEFAULT_TIMEOUT,
        help=f"Timeout for each run in seconds (default: {DEFAULT_TIMEOUT})",
    )
    parser.add_argument(
        "-o",
        "--output-dir",
        type=Path,
        default=None,
        help="Directory to store outputs (creates if not exists)",
    )
    parser.add_argument(
        "--only",
        type=str,
        choices=["orig", "asan", "miayc"],
        help="Run only the specified version",
    )

    args = parser.parse_args()

    benchmark_dir = args.benchmark_dir
    benchmark_name = args.benchmark_name
    cmd_args = args.args.split() if args.args else []
    iterations = args.iterations
    timeout = args.timeout
    output_dir = args.output_dir
    only_version = args.only

    if not benchmark_dir.exists():
        print(f"Error: Benchmark directory not found: {benchmark_dir}")
        return 1

    if output_dir:
        output_dir.mkdir(parents=True, exist_ok=True)

    # 查找可执行文件
    executables = find_executables(benchmark_dir, benchmark_name)

    if not executables:
        print(
            f"Error: No executables found for benchmark {benchmark_name} in {benchmark_dir}"
        )
        return 1

    # 检查是否找到所有版本
    for version in ["orig", "asan", "miayc"]:
        if version not in executables and not only_version:
            print(f"Warning: No {version} executable found")

    # 运行基准测试
    results = []

    for version, executable_path in executables.items():
        if only_version and version != only_version:
            continue

        result = run_benchmark(
            executable_path=executable_path,
            benchmark_name=benchmark_name,
            version=version,
            args=cmd_args,
            iterations=iterations,
            timeout=timeout,
            output_dir=output_dir,
        )
        results.append(result)

    # 输出摘要
    print("\n" + "=" * 80)
    print(f"BENCHMARK SUMMARY: {benchmark_name}")
    print("=" * 80)

    # 制作比较表格
    success_results = [r for r in results if r["success"]]
    if success_results:
        # 找出基准版本（原始版本）
        baseline = next((r for r in success_results if r["version"] == "orig"), None)

        print(f"{'Version':<10} {'Time (s)':<12} {'Overhead':<12} {'Successful'}")
        print(f"{'-'*10} {'-'*12} {'-'*12} {'-'*10}")

        for result in sorted(success_results, key=lambda r: r["version"]):
            version = result["version"]
            avg_time = result["avg_time"]
            successful = f"{result['successful_runs']}/{result['total_runs']}"

            # 计算相对于基准的开销
            overhead = "baseline" if version == "orig" else "N/A"
            if baseline and version != "orig":
                overhead_pct = (avg_time / baseline["avg_time"] - 1) * 100
                overhead = f"+{overhead_pct:.2f}%"

            print(f"{version:<10} {avg_time:<12.2f} {overhead:<12} {successful}")

    # 保存详细结果到CSV
    if output_dir:
        csv_path = output_dir / f"{benchmark_name}_results.csv"
        with open(csv_path, "w", newline="") as csvfile:
            fieldnames = [
                "benchmark",
                "version",
                "successful_runs",
                "total_runs",
                "min_time",
                "max_time",
                "avg_time",
                "stddev",
            ]
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()

            for result in results:
                if result["success"]:
                    row = {field: result.get(field, "N/A") for field in fieldnames}
                    writer.writerow(row)

        print(f"\nDetailed results saved to: {csv_path}")

    print("\nAll tests completed.")

    return 0


if __name__ == "__main__":
    exit(main())
