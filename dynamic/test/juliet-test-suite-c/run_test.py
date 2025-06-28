import os
import subprocess
import time
import csv
import sys
import statistics
import multiprocessing
import shutil
import argparse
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
TIMEOUT = 60  # Valgrind 较慢，增加超时时间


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


@dataclass
class ValgrindConfig(TestConfig):
    """Valgrind配置"""

    def __init__(self):
        super().__init__(
            name="valgrind",
            compile_flags=["-g", "-O2"],  # Valgrind需要普通编译的二进制文件
        )


# ===================== 核心测试函数 =====================
def compile_ir(
    ir_path: str, output_exec: str, config: TestConfig, clang_path: str
) -> bool:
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


def run_program_and_measure_time(
    exec_path: str, wrapper_cmd: Optional[List[str]] = None
) -> Optional[float]:
    timings = []
    run_cmd = (wrapper_cmd or []) + [exec_path]
    for _ in range(RUNS_PER_TEST):
        try:
            start_time = time.perf_counter()
            subprocess.run(
                run_cmd,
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

    wrapper = None
    if config.name == "valgrind":
        # Valgrind需要包装器命令来运行
        wrapper = ["valgrind", "--tool=memcheck", "--leak-check=no"]

    run_time = run_program_and_measure_time(exec_path, wrapper_cmd=wrapper)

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
        "valgrind": BASE_CLANG,  # Valgrind使用基础编译器进行普通编译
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
        valgrind_time = res.get("valgrind_time")

        if original_time and modified_time:
            res["mod_vs_orig_percent"] = ((modified_time / original_time) - 1) * 100
        else:
            res["mod_vs_orig_percent"] = None

        if valgrind_time and modified_time:
            res["mod_vs_valgrind_percent"] = ((modified_time / valgrind_time) - 1) * 100
        else:
            res["mod_vs_valgrind_percent"] = None

    # 保存到CSV
    fieldnames = [
        "category",
        "file",
        "original_asan_time",
        "modified_asan_time",
        "valgrind_time",
        "mod_vs_orig_percent",
        "mod_vs_valgrind_percent",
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
    successful_runs = {
        "original_asan": sum(
            1 for r in results if r.get("original_asan_time") is not None
        ),
        "modified_asan": sum(
            1 for r in results if r.get("modified_asan_time") is not None
        ),
        "valgrind": sum(1 for r in results if r.get("valgrind_time") is not None),
    }

    mod_vs_orig_diffs = [
        r["mod_vs_orig_percent"]
        for r in results
        if r.get("mod_vs_orig_percent") is not None
    ]
    mod_vs_valgrind_diffs = [
        r["mod_vs_valgrind_percent"]
        for r in results
        if r.get("mod_vs_valgrind_percent") is not None
    ]

    avg_mod_vs_orig = statistics.mean(mod_vs_orig_diffs) if mod_vs_orig_diffs else 0.0
    avg_mod_vs_valgrind = (
        statistics.mean(mod_vs_valgrind_diffs) if mod_vs_valgrind_diffs else 0.0
    )

    print("\n📊 测试摘要:")
    print(f"总测试数: {total_cases}")
    for name, count in successful_runs.items():
        print(
            f"{name.replace('_', ' ').title()} 成功率: {count}/{total_cases} ({count/total_cases:.1%})"
        )

    print("\n⏱️ 平均时间开销对比 (正数表示变慢, 负数表示变快):")
    print(f"  - 修改ASan vs. 原始ASan: {avg_mod_vs_orig:+.2f}%")
    print(f"  - 修改ASan vs. Valgrind: {avg_mod_vs_valgrind:+.2f}%")


# ===================== 主程序 =====================
def main():
    # 添加命令行参数解析
    parser = argparse.ArgumentParser(
        description="Run ASan/Valgrind comparison tests on Juliet test suite."
    )
    parser.add_argument(
        "--cwe",
        nargs="+",
        help="A list of CWE numbers to test (e.g., 121 122). If not provided, all tests are run.",
    )
    args = parser.parse_args()

    # 验证路径和环境
    if not shutil.which("valgrind"):
        print("错误: 系统中未找到 'valgrind'。请先安装它。")
        sys.exit(1)

    for path in [TEST_DIR, BASE_CLANG, MODIFIED_CLANG]:
        if not os.path.exists(path):
            print(f"错误: 路径不存在: {path}")
            sys.exit(1)

    os.makedirs(TEMP_DIR, exist_ok=True)

    # 准备测试配置
    configs = [OriginalAsanConfig(), ModifiedAsanConfig(), ValgrindConfig()]

    # 收集所有测试用例
    all_test_cases = [
        os.path.join(root, file)
        for root, _, files in os.walk(TEST_DIR)
        for file in files
        if file.endswith(".ll")
    ]

    # 根据命令行参数筛选测试用例
    if args.cwe:
        cwe_prefixes = tuple(f"CWE{num}" for num in args.cwe)
        test_cases = [
            case
            for case in all_test_cases
            if os.path.basename(os.path.dirname(os.path.dirname(case))).startswith(
                cwe_prefixes
            )
        ]
        print(f"🎯 已选择测试集: CWE {', '.join(args.cwe)}")
    else:
        test_cases = all_test_cases
        print("🎯 将运行所有测试集。")

    if not test_cases:
        print(f"错误: 在 '{TEST_DIR}' 中没有找到匹配的.ll文件。")
        sys.exit(1)

    print(f"🚀 开始ASan与Valgrind时间开销对比测试, 共 {len(test_cases)} 个测试用例")
    print(f"  - 使用 {WORKERS} 个工作进程")
    print(f"  - 每个测试运行 {RUNS_PER_TEST} 次取中位数\n")

    # 使用多进程运行测试
    all_results = []
    with multiprocessing.Pool(processes=WORKERS) as pool:
        tasks = [(case, configs, TEMP_DIR) for case in test_cases]
        for i, result in enumerate(pool.starmap(test_one_case, tasks)):
            all_results.append(result)
            status = "✅" if all(result.get(f"{c.name}_time") for c in configs) else "⚠️"
            print(
                f"[{i+1}/{len(test_cases)}] {status} 完成: {result['category']}/{result['file']}"
            )

    # 处理结果并打印摘要
    process_results(all_results)
    print_summary(all_results)

    print(f"\n✅ 测试完成。详细结果已保存到 {OUTPUT_CSV}")


if __name__ == "__main__":
    main()
