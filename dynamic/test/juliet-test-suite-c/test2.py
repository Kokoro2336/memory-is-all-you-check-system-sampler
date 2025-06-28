#!/usr/bin/env python3
import os
import subprocess
import time
import csv
import sys
import statistics
import multiprocessing
import psutil
from collections import defaultdict
from dataclasses import dataclass, field
from typing import List, Dict, Tuple, Optional

# ===================== 用户配置区域 =====================
# 在这里修改配置参数

# Juliet测试集的IR文件目录
TEST_DIR = "juliet-test-ir"

# 原始Clang编译器路径
BASE_CLANG = "/home/bonlow/llvm-build-o/bin/clang"

# 修改后的Clang编译器路径
MODIFIED_CLANG = "/home/bonlow/llvm-build/bin/clang"

# Valgrind可执行文件路径（如果已在PATH中，只需写"valgrind"）
VALGRIND_PATH = "valgrind"

# 输出CSV文件路径
OUTPUT_CSV = "tool_comparison.csv"

# 临时二进制文件目录
TEMP_DIR = "temp_binaries"

# 并行工作进程数（默认为CPU核心数）
WORKERS = multiprocessing.cpu_count()

# 每个测试的运行次数
RUNS_PER_TEST = 5

# 执行超时时间（秒）
TIMEOUT = 15

# Valgrind专用超时时间（通常需要更长）
VALGRIND_TIMEOUT = 120

# ===================== 配置结构定义 =====================
@dataclass
class TestConfig:
    """测试配置的基类"""
    name: str  # 配置名称
    timeout: int = TIMEOUT  # 超时时间(秒)
    runs: int = RUNS_PER_TEST  # 运行次数
    compile_flags: List[str] = field(default_factory=list)  # 编译标志
    run_prefix: List[str] = field(default_factory=list)  # 运行前缀命令

@dataclass
class DirectCompileConfig(TestConfig):
    """直接编译配置"""
    def __init__(self):
        super().__init__(
            name="direct",
            compile_flags=["-O1"]
        )

@dataclass
class OriginalAsanConfig(TestConfig):
    """原始ASan配置"""
    def __init__(self):
        super().__init__(
            name="original_asan",
            compile_flags=["-O1", "-fsanitize=address"]
        )

@dataclass
class ModifiedAsanConfig(TestConfig):
    """修改后的ASan配置"""
    def __init__(self):
        super().__init__(
            name="modified_asan",
            compile_flags=["-O1", "-fsanitize=address"]
        )

@dataclass
class ValgrindConfig(TestConfig):
    """Valgrind配置"""
    def __init__(self):
        super().__init__(
            name="valgrind",
            timeout=VALGRIND_TIMEOUT,
            runs=1,  # Valgrind运行较慢，只运行一次
            compile_flags=["-O2", "-g"],  # 需要调试信息
            run_prefix=[VALGRIND_PATH, "--tool=memcheck", "--leak-check=full", "--error-exitcode=1"]
        )

# 添加 Electric Fence (efence) 测试配置
@dataclass
class EfenceConfig(TestConfig):
    """Electric Fence配置"""
    def __init__(self):
        super().__init__(
            name="efence",
            compile_flags=["-O1", "-g", "-lefence"]  # 需要链接efence库
        )

# ===================== 核心测试函数 =====================
def compile_ir(ir_path: str, output_exec: str, config: TestConfig, clang_path: str) -> Tuple[bool, str]:
    """编译IR文件"""
    compile_cmd = [clang_path, ir_path] + config.compile_flags + ["-o", output_exec]
    
    try:
        result = subprocess.run(
            compile_cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=30
        )
        if result.returncode != 0:
            return False, result.stderr.strip()[:500]
        return True, ""
    except subprocess.TimeoutExpired:
        return False, "Compilation timed out"
    except Exception as e:
        return False, str(e)

def run_program(exec_path: str, config: TestConfig) -> Dict[str, Optional[float]]:
    """运行程序并返回性能指标"""
    run_cmd = config.run_prefix + [exec_path]
    metrics = {
        "time": [],
        "memory": []  # 峰值内存使用 (KB)
    }
    
    for _ in range(config.runs):
        try:
            # 准备内存监控
            mem_monitor = psutil.Process()
            
            # 运行程序并计时
            start_time = time.perf_counter()
            process = subprocess.Popen(
                run_cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            
            peak_mem = 0
            while process.poll() is None:
                try:
                    # 监控内存使用
                    mem_usage = mem_monitor.memory_info().rss / 1024  # 转换为KB
                    if mem_usage > peak_mem:
                        peak_mem = mem_usage
                    time.sleep(0.01)  # 减少CPU占用
                except psutil.NoSuchProcess:
                    break
            
            # 等待进程结束
            process.wait(timeout=max(0, config.timeout - (time.perf_counter() - start_time)))
            elapsed = time.perf_counter() - start_time
            
            # 记录指标
            metrics["time"].append(elapsed)
            metrics["memory"].append(peak_mem)
            
        except (subprocess.TimeoutExpired, TimeoutError):
            # 超时处理
            if process and process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=2)
                except:
                    process.kill()
            metrics["time"].append(None)
            metrics["memory"].append(None)
        except Exception:
            metrics["time"].append(None)
            metrics["memory"].append(None)
    
    # 计算中位数（忽略None值）
    results = {}
    for metric, values in metrics.items():
        valid_values = [v for v in values if v is not None]
        if valid_values:
            results[metric] = statistics.median(valid_values)
        else:
            results[metric] = None
    
    return results

def get_binary_size(exec_path: str) -> int:
    """获取二进制文件大小（字节）"""
    try:
        return os.path.getsize(exec_path)
    except OSError:
        return 0

def test_one_config(ir_path: str, config: TestConfig, temp_dir: str, clang_path: str) -> Dict:
    """测试单一配置的多个指标"""
    file_name = os.path.basename(ir_path)
    cwe_category = os.path.basename(os.path.dirname(ir_path))
    exec_name = f"{cwe_category}_{file_name.replace('.ll', '')}_{config.name}.out"
    exec_path = os.path.join(temp_dir, exec_name)
    
    # 编译
    success, error = compile_ir(ir_path, exec_path, config, clang_path)
    if not success:
        return {
            f"{config.name}_time": None,
            f"{config.name}_memory": None,
            f"{config.name}_size": None,
            f"{config.name}_error": error
        }
    
    # 获取二进制大小
    binary_size = get_binary_size(exec_path)
    
    # 运行并获取性能指标
    run_metrics = run_program(exec_path, config)
    
    # 清理
    try:
        os.remove(exec_path)
    except OSError:
        pass
    
    return {
        f"{config.name}_time": run_metrics.get("time"),
        f"{config.name}_memory": run_metrics.get("memory"),
        f"{config.name}_size": binary_size
    }

def test_one_case(ir_path: str, configs: List[TestConfig], temp_dir: str) -> Dict:
    """测试一个IR文件的所有配置和指标"""
    results = {
        "category": os.path.basename(os.path.dirname(ir_path)),
        "file": os.path.basename(ir_path)
    }
    
    # 为不同配置使用不同的Clang
    clang_map = {
        "direct": BASE_CLANG,
        "original_asan": BASE_CLANG,
        "modified_asan": MODIFIED_CLANG,
        "valgrind": BASE_CLANG,  # Valgrind使用原始Clang编译
        "efence": BASE_CLANG    # Electric Fence使用原始Clang编译
    }
    
    for config in configs:
        clang_path = clang_map.get(config.name, BASE_CLANG)
        config_results = test_one_config(ir_path, config, temp_dir, clang_path)
        results.update(config_results)
    
    return results

# ===================== 结果处理与输出 =====================
def calculate_metrics(results: List[Dict]) -> None:
    """计算性能指标和开销"""
    for res in results:
        # 时间开销
        if res.get("direct_time") and res.get("original_asan_time"):
            res["original_time_overhead"] = (res["original_asan_time"] / res["direct_time"] - 1) * 100
        
        if res.get("direct_time") and res.get("modified_asan_time"):
            res["modified_time_overhead"] = (res["modified_asan_time"] / res["direct_time"] - 1) * 100
        
        if res.get("original_asan_time") and res.get("modified_asan_time"):
            res["asan_time_difference"] = (res["modified_asan_time"] / res["original_asan_time"] - 1) * 100
        
        if res.get("direct_time") and res.get("valgrind_time"):
            res["valgrind_time_overhead"] = (res["valgrind_time"] / res["direct_time"] - 1) * 100
        
        # 添加efence时间开销计算
        if res.get("direct_time") and res.get("efence_time"):
            res["efence_time_overhead"] = (res["efence_time"] / res["direct_time"] - 1) * 100
        
        # 内存开销
        if res.get("direct_memory") and res.get("original_asan_memory"):
            res["original_memory_overhead"] = (res["original_asan_memory"] / res["direct_memory"] - 1) * 100
        
        if res.get("direct_memory") and res.get("modified_asan_memory"):
            res["modified_memory_overhead"] = (res["modified_asan_memory"] / res["direct_memory"] - 1) * 100
        
        if res.get("original_asan_memory") and res.get("modified_asan_memory"):
            res["asan_memory_difference"] = (res["modified_asan_memory"] / res["original_asan_memory"] - 1) * 100
        
        if res.get("direct_memory") and res.get("valgrind_memory"):
            res["valgrind_memory_overhead"] = (res["valgrind_memory"] / res["direct_memory"] - 1) * 100
        
        # 添加efence内存开销计算
        if res.get("direct_memory") and res.get("efence_memory"):
            res["efence_memory_overhead"] = (res["efence_memory"] / res["direct_memory"] - 1) * 100
        
        # 二进制大小开销
        if res.get("direct_size") and res.get("original_asan_size"):
            res["original_size_overhead"] = (res["original_asan_size"] / res["direct_size"] - 1) * 100
        
        if res.get("direct_size") and res.get("modified_asan_size"):
            res["modified_size_overhead"] = (res["modified_asan_size"] / res["direct_size"] - 1) * 100
        
        if res.get("original_asan_size") and res.get("modified_asan_size"):
            res["asan_size_difference"] = (res["modified_asan_size"] / res["original_asan_size"] - 1) * 100
        
        if res.get("direct_size") and res.get("valgrind_size"):
            res["valgrind_size_overhead"] = (res["valgrind_size"] / res["direct_size"] - 1) * 100
        
        # 添加efence大小开销计算
        if res.get("direct_size") and res.get("efence_size"):
            res["efence_size_overhead"] = (res["efence_size"] / res["direct_size"] - 1) * 100

def save_results(results: List[Dict], output_csv: str) -> None:
    """保存结果到CSV"""
    if not results:
        return
    
    # 收集所有可能的字段
    fieldnames = set()
    for res in results:
        fieldnames.update(res.keys())
    
    # 确保关键字段在最前面
    primary_fields = [
        "category", "file",
        "direct_time", "direct_memory", "direct_size",
        "original_asan_time", "original_asan_memory", "original_asan_size",
        "modified_asan_time", "modified_asan_memory", "modified_asan_size",
        "valgrind_time", "valgrind_memory", "valgrind_size",
        "efence_time", "efence_memory", "efence_size"  # 添加efence字段
    ]
    
    # 添加计算的开销字段
    overhead_fields = [
        "original_time_overhead", "modified_time_overhead", "asan_time_difference", "valgrind_time_overhead",
        "efence_time_overhead",  # efence时间开销
        "original_memory_overhead", "modified_memory_overhead", "asan_memory_difference", "valgrind_memory_overhead",
        "efence_memory_overhead",  # efence内存开销
        "original_size_overhead", "modified_size_overhead", "asan_size_difference", "valgrind_size_overhead",
        "efence_size_overhead"   # efence大小开销
    ]
    
    # 错误字段
    error_fields = [f for f in fieldnames if f.endswith("_error")]
    
    # 最终字段顺序
    final_fields = primary_fields + overhead_fields + sorted(error_fields)
    
    with open(output_csv, "w", newline="") as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=final_fields)
        writer.writeheader()
        writer.writerows(results)

def print_summary(results: List[Dict]) -> None:
    """打印结果摘要"""
    if not results:
        return
    
    # 计算统计数据
    stats = {
        "total": len(results),
        "direct_success": sum(1 for r in results if r.get("direct_time") is not None),
        "original_success": sum(1 for r in results if r.get("original_asan_time") is not None),
        "modified_success": sum(1 for r in results if r.get("modified_asan_time") is not None),
        "valgrind_success": sum(1 for r in results if r.get("valgrind_time") is not None),
        "efence_success": sum(1 for r in results if r.get("efence_time") is not None),  # efence成功率
    }
    
    # 计算平均开销
    def calc_avg_overhead(field):
        values = [r[field] for r in results if r.get(field) is not None]
        return statistics.mean(values) if values else None
    
    metrics = {
        "原始ASan时间开销": calc_avg_overhead("original_time_overhead"),
        "修改ASan时间开销": calc_avg_overhead("modified_time_overhead"),
        "ASan时间差异": calc_avg_overhead("asan_time_difference"),
        "Valgrind时间开销": calc_avg_overhead("valgrind_time_overhead"),
        "Electric Fence时间开销": calc_avg_overhead("efence_time_overhead"),  # efence时间开销
        "原始ASan内存开销": calc_avg_overhead("original_memory_overhead"),
        "修改ASan内存开销": calc_avg_overhead("modified_memory_overhead"),
        "ASan内存差异": calc_avg_overhead("asan_memory_difference"),
        "Valgrind内存开销": calc_avg_overhead("valgrind_memory_overhead"),
        "Electric Fence内存开销": calc_avg_overhead("efence_memory_overhead"),  # efence内存开销
        "原始ASan大小开销": calc_avg_overhead("original_size_overhead"),
        "修改ASan大小开销": calc_avg_overhead("modified_size_overhead"),
        "ASan大小差异": calc_avg_overhead("asan_size_difference"),
        "Valgrind大小开销": calc_avg_overhead("valgrind_size_overhead"),
        "Electric Fence大小开销": calc_avg_overhead("efence_size_overhead")  # efence大小开销
    }
    
    # 计算平均二进制大小
    def calc_avg_size(prefix):
        sizes = [r[f"{prefix}_size"] for r in results if r.get(f"{prefix}_size") is not None]
        return statistics.mean(sizes) if sizes else None
    
    sizes = {
        "直接编译平均大小": calc_avg_size("direct"),
        "原始ASan平均大小": calc_avg_size("original_asan"),
        "修改ASan平均大小": calc_avg_size("modified_asan"),
        "Valgrind平均大小": calc_avg_size("valgrind"),
        "Electric Fence平均大小": calc_avg_size("efence")  # efence平均大小
    }
    
    print("\n📊 测试摘要:")
    print(f"总测试数: {stats['total']}")
    print(f"直接编译成功: {stats['direct_success']}/{stats['total']} ({stats['direct_success']/stats['total']:.1%})")
    print(f"原始ASan成功: {stats['original_success']}/{stats['total']} ({stats['original_success']/stats['total']:.1%})")
    print(f"修改ASan成功: {stats['modified_success']}/{stats['total']} ({stats['modified_success']/stats['total']:.1%})")
    print(f"Valgrind成功: {stats['valgrind_success']}/{stats['total']} ({stats['valgrind_success']/stats['total']:.1%})")
    print(f"Electric Fence成功: {stats['efence_success']}/{stats['total']} ({stats['efence_success']/stats['total']:.1%})")
    
    print("\n⏱️ 时间开销:")
    for name, value in metrics.items():
        if value is not None and "时间" in name:
            print(f"{name}: {value:+.1f}%")
    
    print("\n💾 内存开销:")
    for name, value in metrics.items():
        if value is not None and "内存" in name:
            print(f"{name}: {value:+.1f}%")
    
    print("\n📦 二进制大小:")
    for name, value in sizes.items():
        if value is not None:
            print(f"{name}: {value/1024:.1f} KB")  # 转换为KB
    
    print("\n📐 二进制大小开销:")
    for name, value in metrics.items():
        if value is not None and "大小" in name:
            print(f"{name}: {value:+.1f}%")

# ===================== 主程序 =====================
def main():
    # 验证输入路径
    if not os.path.isdir(TEST_DIR):
        print(f"错误: 测试目录不存在: {TEST_DIR}")
        sys.exit(1)
    
    if not os.path.isfile(BASE_CLANG):
        print(f"错误: 原始Clang编译器不存在: {BASE_CLANG}")
        sys.exit(1)
    
    if not os.path.isfile(MODIFIED_CLANG):
        print(f"错误: 修改后的Clang编译器不存在: {MODIFIED_CLANG}")
        sys.exit(1)
    
    # 检查Valgrind是否可用
    try:
        subprocess.run([VALGRIND_PATH, "--version"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except FileNotFoundError:
        print(f"警告: Valgrind在 {VALGRIND_PATH} 不可用, Valgrind测试将被跳过")
    
    # 创建临时目录
    os.makedirs(TEMP_DIR, exist_ok=True)
    
    # 准备测试配置 - 添加EfenceConfig
    configs = [
        DirectCompileConfig(),
        OriginalAsanConfig(),
        ModifiedAsanConfig(),
        ValgrindConfig(),
        EfenceConfig()  # 添加Electric Fence测试
    ]
    
    # 收集所有测试用例
    test_cases = []
    for root, dirs, files in os.walk(TEST_DIR):
        for file in files:
            if file.endswith(".ll"):
                test_cases.append(os.path.join(root, file))
    
    if not test_cases:
        print("错误: 测试目录中没有找到.ll文件")
        sys.exit(1)
    
    print(f"🚀 开始性能比较测试, 共 {len(test_cases)} 个测试用例")
    print(f"  - 配置: {', '.join(c.name for c in configs)}")
    print(f"  - 使用 {WORKERS} 个工作进程")
    print(f"  - 每个测试运行次数: {RUNS_PER_TEST}")
    print(f"  - 超时时间: {TIMEOUT}秒 (Valgrind: {VALGRIND_TIMEOUT}秒)\n")
    
    # 使用多进程运行测试
    results = []
    with multiprocessing.Pool(processes=WORKERS) as pool:
        tasks = [(case, configs, TEMP_DIR) for case in test_cases]
        
        for i, result in enumerate(pool.starmap(test_one_case, tasks)):
            results.append(result)
            
            # 打印进度
            success_flags = [
                result.get("direct_time") is not None,
                result.get("original_asan_time") is not None,
                result.get("modified_asan_time") is not None,
                result.get("valgrind_time") is not None,
                result.get("efence_time") is not None  # 添加efence状态
            ]
            
            status = "✅" if all(success_flags) else "⚠️"
            print(f"[{i+1}/{len(test_cases)}] {status} {result['category']}/{result['file']}")
    
    # 计算性能指标
    calculate_metrics(results)
    
    # 保存结果
    save_results(results, OUTPUT_CSV)
    
    # 打印摘要
    print_summary(results)
    
    print(f"\n✅ 测试完成。结果已保存到 {OUTPUT_CSV}")

if __name__ == "__main__":
    main()
