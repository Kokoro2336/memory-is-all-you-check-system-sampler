#!/usr/bin/env python3
"""
LLVM ASan 性能测试自动化脚本
功能：
1. 编译测试集（原始IR、旧ASan、新ASan）
2. 运行性能测试（运行时/内存/缓存）
3. 收集LLVM-IR变化指标
4. 生成可视化报告
"""

import os
import re
import csv
import time
import shutil
import argparse
import subprocess
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from collections import defaultdict

# 配置参数
TEST_IR_ROOT = "./juliet-test-ir"
RESULTS_DIR = "./asan_perf_results"
OLD_CLANG = "clang"  # 旧版Clang路径
NEW_CLANG = "clang"  # 新版Clang路径
PERF_EVENTS = [
    "instructions",
    "cycles",
    "branch-misses",
    "cache-misses",
    "cache-references"
]
RUNS_PER_TEST = 10  # 每个测试运行次数

def setup_environment():
    """创建测试环境"""
    os.makedirs(RESULTS_DIR, exist_ok=True)
    os.makedirs(os.path.join(RESULTS_DIR, "binaries"), exist_ok=True)
    os.makedirs(os.path.join(RESULTS_DIR, "perf_data"), exist_ok=True)
    os.makedirs(os.path.join(RESULTS_DIR, "ir_data"), exist_ok=True)

def find_test_cases():
    """发现所有测试用例"""
    test_cases = []
    for cwe_dir in os.listdir(TEST_IR_ROOT):
        cwe_path = os.path.join(TEST_IR_ROOT, cwe_dir)
        if os.path.isdir(cwe_path):
            for ir_file in os.listdir(cwe_path):
                if ir_file.endswith(".ll"):
                    test_cases.append((cwe_dir, ir_file))
    return test_cases

def compile_test_case(cwe, ir_file, clang_path, mode):
    """编译测试用例"""
    ir_path = os.path.join(TEST_IR_ROOT, cwe, ir_file)
    bin_name = f"{os.path.splitext(ir_file)[0]}_{mode}"
    bin_path = os.path.join(RESULTS_DIR, "binaries", bin_name)
    
    cmd = [
        clang_path,
        "-fsanitize=address",
         ir_path,
        "-o", bin_path
    ]
    
    # 基准模式不启用ASan
    if mode == "baseline":
        cmd.remove("-fsanitize=address")
    
    try:
        subprocess.run(cmd, check=True, stderr=subprocess.PIPE)
        return bin_path
    except subprocess.CalledProcessError as e:
        print(f"编译失败 {mode}/{cwe}/{ir_file}: {e.stderr.decode()}")
        return None

def run_perf_test(bin_path, run_id):
    """运行性能测试并收集指标"""
    perf_file = os.path.join(
        RESULTS_DIR, "perf_data", 
        f"{os.path.basename(bin_path)}_{run_id}.perf"
    )
    
    perf_cmd = [
        "perf", "stat", "-x", ",",
        "-e", ",".join(PERF_EVENTS),
        bin_path
    ]
    
    # 收集内存信息
    asan_env = os.environ.copy()
    asan_env["ASAN_OPTIONS"] = "verbosity=1"
    
    start_time = time.time()
    try:
        result = subprocess.run(
            perf_cmd, 
            env=asan_env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True
        )
    except Exception as e:
        print(f"执行失败 {bin_path}: {str(e)}")
        return None
    
    # 解析性能数据
    perf_data = {}
    for line in result.stdout.split('\n'):
        # 统一处理 perf 的 CSV 格式输出
        if re.match(r'^\d+[\.\d]*,.*', line):  # 匹配数字开头的行
            parts = line.split(',')
            if len(parts) >= 3:
                event = parts[2].strip()
                try:
                    # 移除千分位逗号 (e.g., "1,000" -> 1000)
                    value = float(parts[0].replace(',', '').replace('%', ''))
                    perf_data[event] = value
                except ValueError:
                    pass
        
        # 强化 ASan 内存解析
        if "shadow memory" in line:
            match = re.search(r'(\d+)\s*KB', line)  # 匹配 "1234 KB"
            if match:
                perf_data["shadow_mem"] = int(match.group(1))
    
    # 添加执行时间
    perf_data["exec_time"] = time.time() - start_time
    
    # 保存原始数据
    with open(perf_file, "w") as f:
        f.write(result.stdout)
    
    return perf_data

def analyze_ir(ir_path, clang_path):
    """分析IR文件特征"""
    output_file = os.path.join(RESULTS_DIR, "ir_data", os.path.basename(ir_path) + ".ir.stats")
    
    # 使用LLVM分析IR
    cmd = [
        clang_path,
        "-fsanitize=address",
        "-mllvm", "-stats",
        "-c", ir_path,
        "-o", "/dev/null"
    ]
    
    try:
        result = subprocess.run(
            cmd, 
            stdout=subprocess.PIPE, 
            stderr=subprocess.PIPE,
            text=True
        )
    except Exception as e:
        print(f"IR分析失败 {ir_path}: {str(e)}")
        return None
    
    # 解析LLVM统计信息
    ir_stats = {}
    for line in result.stderr.split('\n'):
        if "Number of " in line:
            parts = line.split('-')
            if len(parts) > 1:
                metric = re.sub(r'Number\s+of\s+', '', parts[1].split(':')[0]).lower().strip()     
                value = re.search(r'\d+', parts[0])
                if value:
                    ir_stats[metric] = int(value.group(0))
    
    # 保存原始IR特征
    with open(output_file, "w") as f:
        f.write(result.stderr)
    
    return ir_stats

def generate_visualizations(df):
    """生成可视化报告"""
    # 确保 value 列是数值类型
    # 在绘图代码中添加空值处理
    instr_df = df[df['metric'] == 'instructions'].dropna(subset=['value'])
    if instr_df.empty:
        print("跳过指令数图表：无有效数据")
    else:
        instr_df.groupby(...).plot(...)
    df['value'] = pd.to_numeric(df['value'], errors='coerce')  # 转换失败设为NaN
    
    # 在绘图前检查数据
    for chart_data in [('exec_time', '执行时间对比'), 
                      ('instructions', '指令数对比'),
                      ('shadow_mem', '影子内存占用')]:
        metric, title = chart_data
        subset = df[df['metric'] == metric]
        if subset['value'].isnull().all():
            print(f"警告: {metric} 数据全为NaN，跳过 {title}")
            continue

    pdf_path = os.path.join(RESULTS_DIR, "asan_performance_report.pdf")
    with PdfPages(pdf_path) as pdf:
        plt.figure(figsize=(12, 8))
        
        # 执行时间对比
        plt.subplot(2, 2, 1)
        time_df = df[df['metric'] == 'exec_time']
        time_df.groupby(['test_case', 'mode'])['value'].mean().unstack().plot(
            kind='bar', title='执行时间对比')
        plt.ylabel('时间 (秒)')
        plt.xticks(rotation=45)
        
        # # 指令数对比
        # plt.subplot(2, 2, 2)
        # instr_df = df[df['metric'] == 'instructions']
        # instr_df.groupby(['test_case', 'mode'])['value'].mean().unstack().plot(
        #     kind='bar', title='指令数对比')
        # plt.ylabel('指令数')
        # plt.xticks(rotation=45)
        
        # # 内存开销对比
        # plt.subplot(2, 2, 3)
        # mem_df = df[df['metric'] == 'shadow_mem']
        # mem_df.groupby(['test_case', 'mode'])['value'].mean().unstack().plot(
        #     kind='bar', title='影子内存占用')
        # plt.ylabel('内存 (KB)')
        # plt.xticks(rotation=45)
        
        # # 分支预测失误率
        # plt.subplot(2, 2, 4)
        # branch_df = df[df['metric'] == 'branch-misses']
        # cache_ref = df[df['metric'] == 'cache-references']
        # merged = pd.merge(
        #     branch_df, cache_ref, 
        #     on=['test_case', 'mode', 'run_id'], 
        #     suffixes=('_miss', '_ref')
        # )
        # merged['miss_ratio'] = merged['value_miss'] / merged['value_ref'] * 100
        # merged.groupby(['test_case', 'mode'])['miss_ratio'].mean().unstack().plot(
        #     kind='bar', title='分支预测失误率')
        # plt.ylabel('失误率 (%)')
        # plt.xticks(rotation=45)
        
        # plt.tight_layout()
        # pdf.savefig()
        # plt.close()
        
        # IR特征变化热力图
        ir_metrics = ['instructions', 'basic blocks', 'functions']
        ir_df = df[df['metric'].isin(ir_metrics)]
        pivot = ir_df.pivot_table(
            index='test_case', 
            columns=['mode', 'metric'], 
            values='value'
        )
        
        plt.figure(figsize=(15, 10))
        plt.imshow(pivot, cmap='viridis', aspect='auto')
        plt.colorbar(label='数量')
        plt.title('LLVM IR特征变化热力图')
        plt.xticks(range(len(pivot.columns)), pivot.columns, rotation=90)
        plt.yticks(range(len(pivot.index)), pivot.index)
        pdf.savefig()
        plt.close()

def main():
    parser = argparse.ArgumentParser(description='LLVM ASan 性能测试框架')
    parser.add_argument('--skip-build', action='store_true', help='跳过编译阶段')
    args = parser.parse_args()
    
    setup_environment()
    test_cases = find_test_cases()
    
    # 结果数据结构
    results = []
    
    for cwe, ir_file in test_cases:
        print(f"\n=== 处理测试用例: {cwe}/{ir_file} ===")
        ir_path = os.path.join(TEST_IR_ROOT, cwe, ir_file)
        test_id = f"{cwe}_{os.path.splitext(ir_file)[0]}"
        
        # 1. 编译测试用例
        binaries = {}
        if not args.skip_build:
            print("编译二进制文件...")
            binaries["baseline"] = compile_test_case(cwe, ir_file, NEW_CLANG, "baseline")
            binaries["old_asan"] = compile_test_case(cwe, ir_file, OLD_CLANG, "old_asan")
            binaries["new_asan"] = compile_test_case(cwe, ir_file, NEW_CLANG, "new_asan")
        else:
            # 如果跳过编译，尝试查找现有二进制文件
            for mode in ["baseline", "old_asan", "new_asan"]:
                bin_name = f"{os.path.splitext(ir_file)[0]}_{mode}"
                bin_path = os.path.join(RESULTS_DIR, "binaries", bin_name)
                if os.path.exists(bin_path):
                    binaries[mode] = bin_path
        
        # 2. 运行性能测试
        for mode, bin_path in binaries.items():
            if not bin_path or not os.path.exists(bin_path):
                continue
                
            print(f"运行性能测试: {mode}...")
            for run_id in range(RUNS_PER_TEST):
                perf_data = run_perf_test(bin_path, run_id)
                if perf_data:
                    for metric, value in perf_data.items():
                        results.append({
                            "test_case": test_id,
                            "mode": mode,
                            "metric": metric,
                            "value": value,
                            "run_id": run_id
                        })
        
        # 3. 分析IR变化
        print("分析IR特征...")
        # 原始IR
        orig_ir_stats = analyze_ir(ir_path, NEW_CLANG)
        if orig_ir_stats:
            for metric, value in orig_ir_stats.items():
                results.append({
                    "test_case": test_id,
                    "mode": "original_ir",
                    "metric": metric,
                    "value": value,
                    "run_id": -1
                })
        
        # 新ASan插桩后IR
        new_asan_ir = os.path.join(RESULTS_DIR, "ir_data", f"{test_id}_new_asan.ll")
        shutil.copy(ir_path, new_asan_ir)
        # 这里需要实际运行插桩流程获取最终IR
        # 实际项目中需要捕获-mllvm处理后的IR
        
        # 4. 定期保存结果
        df = pd.DataFrame(results)
        df.to_csv(os.path.join(RESULTS_DIR, "perf_results.csv"), index=False)
    
    # 5. 生成可视化报告
    # 在绘图代码中添加空值处理
    print("生成可视化报告...")
    generate_visualizations(df)
    print(f"测试完成! 结果保存在: {RESULTS_DIR}")

if __name__ == "__main__":
    main()

