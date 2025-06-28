#!/usr/bin/env python3
import os
import subprocess
import time
import csv
import sys
import statistics
import multiprocessing
from dataclasses import dataclass, field
from typing import List, Dict, Optional

# ===================== 用户配置区域 =====================
# Juliet测试集的IR文件目录
TEST_DIR = "juliet-test-ir"

# 原始Clang编译器路径
BASE_CLANG = "/data/llvm-project/bin/clang"

# 修改后的Clang编译器路径
MODIFIED_CLANG = "/home/qiuy/llvm-project/build/bin/clang"

# 输出CSV文件路径
OUTPUT_CSV = "asan_time_comparison.csv"

# 临时二进制文件目录
TEMP_DIR = "temp_binaries"

# 并行工作进程数（默认为CPU核心数）
WORKERS = multiprocessing.cpu_count()

# 每个测试的运行次数，用于取中位数，以获得稳定结果
RUNS_PER_TEST = 5

# 执行超时时间（秒）
TIMEOUT = 20


# ===================== 配置结构定义 =====================
@dataclass
class TestConfig:
    """测试配置的基类"""

    name: str
    compile_flags: List[str] = field(default_factory=list)


@dataclass
class OriginalAsanConfig(TestConfig):
    """原始ASan配置"""

    def __init__(self):
        super().__init__(
            name="original_asan",
            compile_flags=["-g", "-fsanitize=address", "-fsanitize-recover=address"],
        )


@dataclass
class ModifiedAsanConfig(TestConfig):
    """修改后的ASan配置"""

    def __init__(self):
        super().__init__(
            name="modified_asan",
            compile_flags=["-g", "-fsanitize=address", "-fsanitize-recover=address"],
        )


# ===================== 核心测试函数 =====================
def compile_ir(
    ir_path: str, output_exec: str, config: TestConfig, clang_path: str
) -> bool:
    """编译IR文件，成功返回True，失败返回False"""
    compile_cmd = [clang_path, ir_path] + config.compile_flags + ["-o", output_exec]
    try:
        result = subprocess.run(
            compile_cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=30,
        )
        return result.returncode == 0
    except subprocess.TimeoutExpired:
        return False


def run_program_and_measure_time(exec_path: str) -> Optional[float]:
    """运行程序并测量时间，返回中位数时间"""
    timings = []
    for _ in range(RUNS_PER_TEST):
        try:
            start_time = time.perf_counter()
            subprocess.run(
                [exec_path],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=TIMEOUT,
            )
            elapsed = time.perf_counter() - start_time
            timings.append(elapsed)
        except subprocess.TimeoutExpired:
            # 超时也算作一次失败的运行
            continue

    return statistics.median(timings) if timings else None


def test_one_config(
    ir_path: str, config: TestConfig, temp_dir: str, clang_path: str
) -> Dict:
    """测试单一配置的时间"""
    exec_name = f"{os.path.basename(ir_path)}_{config.name}.out"
    exec_path = os.path.join(temp_dir, exec_name)

    if not compile_ir(ir_path, exec_path, config, clang_path):
        return {f"{config.name}_time": None}

    run_time = run_program_and_measure_time(exec_path)

    try:
        os.remove(exec_path)
    except OSError:
        pass

    return {f"{config.name}_time": run_time}


def test_one_case(ir_path: str, configs: List[TestConfig], temp_dir: str) -> Dict:
    """测试一个IR文件的所有配置"""
    results = {
        "category": os.path.basename(os.path.dirname(ir_path)),
        "file": os.path.basename(ir_path),
    }

    clang_map = {
        "original_asan": BASE_CLANG,
        "modified_asan": MODIFIED_CLANG,
    }

    for config in configs:
        clang_path = clang_map[config.name]
        config_results = test_one_config(ir_path, config, temp_dir, clang_path)
        results.update(config_results)

    return results


# ===================== 结果处理与输出 =====================
def process_results(results: List[Dict]):
    """计算时间差异并保存到CSV"""
    if not results:
        return

    # 计算时间差异
    for res in results:
        original_time = res.get("original_asan_time")
        modified_time = res.get("modified_asan_time")
        if original_time and modified_time:
            res["time_difference_percent"] = ((modified_time / original_time) - 1) * 100
        else:
            res["time_difference_percent"] = None

    # 保存到CSV
    fieldnames = [
        "category",
        "file",
        "original_asan_time",
        "modified_asan_time",
        "time_difference_percent",
    ]
    with open(OUTPUT_CSV, "w", newline="") as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(results)


def print_summary(results: List[Dict]):
    """打印结果摘要"""
    if not results:
        print("没有有效的测试结果。")
        return

    total_cases = len(results)
    original_success = sum(
        1 for r in results if r.get("original_asan_time") is not None
    )
    modified_success = sum(
        1 for r in results if r.get("modified_asan_time") is not None
    )

    time_diffs = [
        r["time_difference_percent"]
        for r in results
        if r.get("time_difference_percent") is not None
    ]
    avg_diff = statistics.mean(time_diffs) if time_diffs else 0.0

    print("\n📊 测试摘要:")
    print(f"总测试数: {total_cases}")
    print(
        f"原始ASan成功率: {original_success}/{total_cases} ({original_success/total_cases:.1%})"
    )
    print(
        f"修改ASan成功率: {modified_success}/{total_cases} ({modified_success/total_cases:.1%})"
    )
    print("\n⏱️ 平均时间开销对比:")
    print(f"修改后的ASan相比原始ASan的平均时间变化: {avg_diff:+.2f}%")
    if avg_diff > 0:
        print("(正数表示变慢，负数表示变快)")
    else:
        print("(负数表示变快，正数表示变慢)")


# ===================== 主程序 =====================
def main():
    # 验证路径和环境
    for path in [TEST_DIR, BASE_CLANG, MODIFIED_CLANG]:
        if not os.path.exists(path):
            print(f"错误: 路径不存在: {path}")
            sys.exit(1)

    os.makedirs(TEMP_DIR, exist_ok=True)

    # 准备测试配置
    configs = [OriginalAsanConfig(), ModifiedAsanConfig()]

    # 收集所有测试用例
    test_cases = [
        os.path.join(root, file)
        for root, _, files in os.walk(TEST_DIR)
        for file in files
        if file.endswith(".ll")
    ]

    if not test_cases:
        print(f"错误: 在 '{TEST_DIR}' 中没有找到.ll文件")
        sys.exit(1)

    print(f"🚀 开始ASan时间开销对比测试, 共 {len(test_cases)} 个测试用例")
    print(f"  - 使用 {WORKERS} 个工作进程")
    print(f"  - 每个测试运行 {RUNS_PER_TEST} 次取中位数\n")

    # 使用多进程运行测试
    all_results = []
    with multiprocessing.Pool(processes=WORKERS) as pool:
        tasks = [(case, configs, TEMP_DIR) for case in test_cases]
        for i, result in enumerate(pool.starmap(test_one_case, tasks)):
            all_results.append(result)
            status = (
                "✅"
                if result.get("original_asan_time") and result.get("modified_asan_time")
                else "⚠️"
            )
            print(
                f"[{i+1}/{len(test_cases)}] {status} 完成: {result['category']}/{result['file']}"
            )

    # 处理结果并打印摘要
    process_results(all_results)
    print_summary(all_results)

    print(f"\n✅ 测试完成。详细结果已保存到 {OUTPUT_CSV}")


if __name__ == "__main__":
    main()
