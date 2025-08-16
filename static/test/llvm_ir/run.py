#!/usr/bin/env python3
# filepath: /home/qiuy/2025OS-proj248/static/scripts/compile_with_asan.py

import os
import subprocess
import time
import argparse
import csv
import statistics
import concurrent.futures
from pathlib import Path
from typing import Dict, List, Tuple, Optional

# 配置
DEFAULT_ITERATIONS = 3  # 每个测试运行几次以获得平均值
DEFAULT_TIMEOUT = 600  # 每个测试最长运行10分钟
DEFAULT_MAX_WORKERS = 3  # 默认并行运行的迭代数量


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


def run_single_iteration(
    iteration: int,
    executable_path: Path,
    args: List[str],
    timeout: int,
    output_dir: Optional[Path] = None,
    benchmark_name: str = "",
    version: str = "",
) -> Tuple[int, bool, float]:
    """
    运行单次迭代，返回(迭代索引, 成功状态, 运行时间)
    """
    print(f"\nIteration {iteration+1}:")

    # 准备输出文件路径
    stdout_file = None
    stderr_file = None
    # 运行命令
    cmd = [str(executable_path)] + args
    success, elapsed = run_command(cmd, timeout, stdout_file, stderr_file)

    return iteration, success, elapsed


def run_benchmark(
    executable_path: Path,
    benchmark_name: str,
    version: str,
    args: List[str] = None,
    iterations: int = DEFAULT_ITERATIONS,
    timeout: int = DEFAULT_TIMEOUT,
    output_dir: Optional[Path] = None,
    parallel: bool = False,
    max_workers: int = DEFAULT_MAX_WORKERS,
) -> Dict:
    """
    运行基准测试，收集多次运行的时间数据，可选择并行运行迭代

    参数:
        executable_path: 可执行文件路径
        benchmark_name: 基准测试名称
        version: 版本标识 ('orig', 'asan', 'miayc')
        args: 传递给可执行文件的参数
        iterations: 重复运行次数
        timeout: 单次运行超时时间(秒)
        output_dir: 输出目录，用于保存stdout/stderr
        parallel: 是否并行运行迭代
        max_workers: 最大并行工作线程数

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
    print(f"Mode: {'Parallel' if parallel else 'Sequential'} execution")

    # 如果并行运行
    if parallel and iterations > 1:
        actual_workers = min(max_workers, iterations)
        print(
            f"Running {iterations} iterations in parallel with {actual_workers} workers"
        )

        # 使用线程池并行运行迭代
        with concurrent.futures.ThreadPoolExecutor(
            max_workers=actual_workers
        ) as executor:
            # 提交所有迭代到线程池
            future_to_iteration = {
                executor.submit(
                    run_single_iteration,
                    i,
                    executable_path,
                    args,
                    timeout,
                    output_dir,
                    benchmark_name,
                    version,
                ): i
                for i in range(iterations)
            }

            # 收集结果
            for future in concurrent.futures.as_completed(future_to_iteration):
                try:
                    iteration, success, elapsed = future.result()
                    if success:
                        times.append(elapsed)
                        successful_runs += 1
                        print(
                            f"  Iteration {iteration+1} completed in {elapsed:.2f} seconds"
                        )
                    else:
                        print(f"  Iteration {iteration+1} failed")
                except Exception as e:
                    print(f"  Iteration failed with exception: {e}")
    else:
        # 顺序运行迭代
        for i in range(iterations):
            iteration, success, elapsed = run_single_iteration(
                i, executable_path, args, timeout, output_dir, benchmark_name, version
            )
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

        print(f"\nSummary for {benchmark_name} - {version}:")
        print(f"  Successful runs: {successful_runs}/{iterations}")
        print(f"  Average time: {result['avg_time']:.2f} seconds")
        print(
            f"  Min/Max time: {result['min_time']:.2f}/{result['max_time']:.2f} seconds"
        )
        if "stddev" in result:
            print(f"  Standard deviation: {result['stddev']:.2f} seconds")

    return result


def find_executables(benchmark_dir: Path, benchmark_name: str) -> Dict[str, Path]:
    """
    在给定目录中查找不同版本的可执行文件

    返回:
        包含各版本可执行文件路径的字典
    """
    expected_versions = {
        "orig": [
            f"{benchmark_name}",
            f"{benchmark_name}.std.no-asan.exe",
            f"{benchmark_name}.no-asan.exe",
        ],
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


def calculate_metrics(results: List[Dict]) -> Dict:
    """
    计算各种性能指标

    返回:
        包含各种比率的字典
    """
    metrics = {}

    # 获取各版本结果
    orig_result = next(
        (r for r in results if r["version"] == "orig" and r["success"]), None
    )
    asan_result = next(
        (r for r in results if r["version"] == "asan" and r["success"]), None
    )
    miayc_result = next(
        (r for r in results if r["version"] == "miayc" and r["success"]), None
    )

    # 计算开销比率
    if orig_result and asan_result:
        asan_overhead = (asan_result["avg_time"] / orig_result["avg_time"] - 1) * 100
        metrics["asan_overhead"] = asan_overhead

    if orig_result and miayc_result:
        miayc_overhead = (miayc_result["avg_time"] / orig_result["avg_time"] - 1) * 100
        metrics["miayc_overhead"] = miayc_overhead

    # 计算miayc相对于asan的优化率
    if asan_result and miayc_result:
        # 正值表示优化了多少百分比，负值表示性能下降了多少百分比
        miayc_improvement = (
            1 - miayc_result["avg_time"] / asan_result["avg_time"]
        ) * 100
        metrics["miayc_improvement"] = miayc_improvement

        # 如果两者都有orig基线，计算标准化的开销减少
        if "asan_overhead" in metrics and "miayc_overhead" in metrics:
            if metrics["asan_overhead"] > 0:  # 防止除零
                overhead_reduction = (
                    (metrics["asan_overhead"] - metrics["miayc_overhead"])
                    / metrics["asan_overhead"]
                    * 100
                )
                metrics["overhead_reduction"] = overhead_reduction

    return metrics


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
        "benchmark_names",
        type=str,
        nargs="+",
        help="Names of benchmarks to run (e.g., 'mcf' 'hmmer')",
    )
    parser.add_argument(
        "-a",
        "--args",
        type=str,
        default="",
        help="Arguments to pass to the benchmark executable (same for all benchmarks)",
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
    parser.add_argument(
        "-p",
        "--parallel",
        action="store_true",
        help="Run iterations in parallel within each benchmark",
    )
    parser.add_argument(
        "-j",
        "--jobs",
        type=int,
        default=DEFAULT_MAX_WORKERS,
        help=f"Maximum number of parallel iterations per benchmark (default: {DEFAULT_MAX_WORKERS})",
    )

    args = parser.parse_args()

    benchmark_dir = args.benchmark_dir
    benchmark_names = args.benchmark_names
    cmd_args = args.args.split() if args.args else []
    iterations = args.iterations
    timeout = args.timeout
    output_dir = args.output_dir
    only_version = args.only
    parallel = args.parallel
    max_workers = args.jobs

    if not benchmark_dir.exists():
        print(f"Error: Benchmark directory not found: {benchmark_dir}")
        return 1

    if output_dir:
        output_dir.mkdir(parents=True, exist_ok=True)

    # 汇总结果
    all_results = {}
    all_metrics = {}

    # 顺序处理每个基准测试
    for benchmark_name in benchmark_names:
        print(f"\n\n{'#'*80}")
        print(f"# Processing benchmark: {benchmark_name}")
        print(f"{'#'*80}")

        # 为每个基准测试创建单独的输出目录
        benchmark_output_dir = None
        if output_dir:
            benchmark_output_dir = output_dir / benchmark_name
            benchmark_output_dir.mkdir(parents=True, exist_ok=True)

        # 查找可执行文件
        executables = find_executables(benchmark_dir, benchmark_name)

        if not executables:
            print(
                f"Error: No executables found for benchmark {benchmark_name} in {benchmark_dir}"
            )
            continue

        # 检查是否找到所有版本
        for version in ["miayc", "asan", "orig"]:
            if version not in executables and not only_version:
                print(f"Warning: No {version} executable found for {benchmark_name}")

        # 运行基准测试的所有版本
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
                output_dir=benchmark_output_dir,
                parallel=parallel,
                max_workers=max_workers,
            )
            results.append(result)

        # 计算性能指标
        success_results = [r for r in results if r["success"]]
        metrics = calculate_metrics(success_results)

        # 保存到汇总结果
        all_results[benchmark_name] = results
        all_metrics[benchmark_name] = metrics

        # 为当前基准测试打印比较表格
        if success_results:
            print(f"\n{'='*60}")
            print(f"BENCHMARK SUMMARY: {benchmark_name}")
            print(f"{'='*60}")

            # 找出基准版本（原始版本）
            baseline = next(
                (r for r in success_results if r["version"] == "orig"), None
            )

            print(f"{'Version':<8} {'Time (s)':<12} {'Overhead':<12} {'Successful'}")
            print(f"{'-'*8} {'-'*12} {'-'*12} {'-'*10}")

            for result in sorted(success_results, key=lambda r: r["version"]):
                version = result["version"]
                avg_time = result["avg_time"]
                successful = f"{result['successful_runs']}/{result['total_runs']}"

                # 计算相对于基准的开销
                overhead = "baseline" if version == "orig" else "N/A"
                if baseline and version != "orig":
                    overhead_pct = (avg_time / baseline["avg_time"] - 1) * 100
                    overhead = f"+{overhead_pct:.2f}%"

                print(f"{version:<8} {avg_time:<12.2f} {overhead:<12} {successful}")

            # 显示性能指标
            if metrics:
                print("\nPERFORMANCE METRICS:")

                if "asan_overhead" in metrics:
                    print(
                        f"ASan Overhead: +{metrics['asan_overhead']:.2f}% (vs. no-asan)"
                    )

                if "miayc_overhead" in metrics:
                    print(
                        f"MIAYC Overhead: +{metrics['miayc_overhead']:.2f}% (vs. no-asan)"
                    )

                if "miayc_improvement" in metrics:
                    if metrics["miayc_improvement"] > 0:
                        print(
                            f"MIAYC Performance Improvement: {metrics['miayc_improvement']:.2f}% faster than standard ASan"
                        )
                    else:
                        print(
                            f"MIAYC Performance Regression: {-metrics['miayc_improvement']:.2f}% slower than standard ASan"
                        )

                if "overhead_reduction" in metrics:
                    if metrics["overhead_reduction"] > 0:
                        print(
                            f"Overhead Reduction: MIAYC reduces ASan overhead by {metrics['overhead_reduction']:.2f}%"
                        )
                    else:
                        print(
                            f"Overhead Increase: MIAYC increases ASan overhead by {-metrics['overhead_reduction']:.2f}%"
                        )

    # 输出汇总报告
    if len(benchmark_names) > 1:
        print("\n\n" + "=" * 80)
        print("BENCHMARK SUMMARY FOR ALL TESTS")
        print("=" * 80)

        # 创建比较表格表头
        print(
            f"{'Benchmark':<12} {'Version':<8} {'Time (s)':<10} {'Overhead':<12} {'Successful'}"
        )
        print(f"{'-'*12} {'-'*8} {'-'*10} {'-'*12} {'-'*10}")

        # 按基准测试名称排序处理
        for benchmark_name in sorted(all_results.keys()):
            results = all_results[benchmark_name]
            success_results = [r for r in results if r["success"]]

            if not success_results:
                print(f"{benchmark_name:<12} No successful runs")
                continue

            # 找出基准版本（原始版本）
            baseline = next(
                (r for r in success_results if r["version"] == "orig"), None
            )

            # 打印每个版本的结果
            for result in sorted(success_results, key=lambda r: r["version"]):
                version = result["version"]
                avg_time = result["avg_time"]
                successful = f"{result['successful_runs']}/{result['total_runs']}"

                # 计算相对于基准的开销
                overhead = "baseline" if version == "orig" else "N/A"
                if baseline and version != "orig":
                    overhead_pct = (avg_time / baseline["avg_time"] - 1) * 100
                    overhead = f"+{overhead_pct:.2f}%"

                print(
                    f"{benchmark_name:<12} {version:<8} {avg_time:<10.2f} {overhead:<12} {successful}"
                )

        # 性能指标汇总
        print("\n" + "=" * 80)
        print("PERFORMANCE METRICS SUMMARY")
        print("=" * 80)

        print(
            f"{'Benchmark':<12} {'ASan OH%':<10} {'MIAYC OH%':<10} {'Improvement%':<12} {'OH Reduction%'}"
        )
        print(f"{'-'*12} {'-'*10} {'-'*10} {'-'*12} {'-'*14}")

        for benchmark_name in sorted(all_metrics.keys()):
            metrics = all_metrics[benchmark_name]

            asan_oh = (
                f"{metrics.get('asan_overhead', 'N/A'):.2f}%"
                if "asan_overhead" in metrics
                else "N/A"
            )
            miayc_oh = (
                f"{metrics.get('miayc_overhead', 'N/A'):.2f}%"
                if "miayc_overhead" in metrics
                else "N/A"
            )

            if "miayc_improvement" in metrics:
                imp = metrics["miayc_improvement"]
                imp_str = f"{imp:.2f}%" if imp > 0 else f"{-imp:.2f}% worse"
            else:
                imp_str = "N/A"

            if "overhead_reduction" in metrics:
                red = metrics["overhead_reduction"]
                red_str = f"{red:.2f}%" if red > 0 else f"{-red:.2f}% worse"
            else:
                red_str = "N/A"

            print(
                f"{benchmark_name:<12} {asan_oh:<10} {miayc_oh:<10} {imp_str:<12} {red_str}"
            )

    # 保存详细结果到CSV
    if output_dir:
        # 综合结果CSV
        summary_csv_path = output_dir / "all_benchmarks_summary.csv"
        with open(summary_csv_path, "w", newline="") as csvfile:
            fieldnames = [
                "benchmark",
                "version",
                "avg_time",
                "min_time",
                "max_time",
                "stddev",
                "successful_runs",
                "total_runs",
            ]
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()

            for benchmark_name, results in all_results.items():
                for result in results:
                    if result["success"]:
                        # 创建一行记录
                        row = {
                            "benchmark": benchmark_name,
                            "version": result["version"],
                            "avg_time": result["avg_time"],
                            "min_time": result.get("min_time", "N/A"),
                            "max_time": result.get("max_time", "N/A"),
                            "stddev": result.get("stddev", "N/A"),
                            "successful_runs": result["successful_runs"],
                            "total_runs": result["total_runs"],
                        }
                        writer.writerow(row)

        # 指标汇总CSV
        metrics_csv_path = output_dir / "all_benchmarks_metrics.csv"
        with open(metrics_csv_path, "w", newline="") as csvfile:
            fieldnames = [
                "benchmark",
                "asan_overhead",
                "miayc_overhead",
                "miayc_improvement",
                "overhead_reduction",
            ]
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()

            for benchmark_name, metrics in all_metrics.items():
                row = {"benchmark": benchmark_name}
                row.update({k: metrics.get(k, "N/A") for k in fieldnames[1:]})
                writer.writerow(row)

        print(f"\nSummary results saved to: {summary_csv_path}")
        print(f"Performance metrics saved to: {metrics_csv_path}")

    print("\nAll tests completed.")
    return 0


if __name__ == "__main__":
    exit(main())
