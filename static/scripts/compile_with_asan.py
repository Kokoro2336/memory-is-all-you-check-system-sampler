# MIAYC静态分析器与动态检测器编译脚本
# 输入: LLVM IR (.ll) 文件
# 输出: 插桩数量统计、可执行文件、错误检测结果
import argparse
import subprocess
import sys
import re
import csv
import os
import shutil
import concurrent.futures
import tempfile
from pathlib import Path
from typing import Dict, List, Tuple

# --- 配置 ---
# 请根据你的环境修改以下路径
# Clang 编译器路径
CLANG_PATH = "/home/qiuy/llvm-build/bin/clang"
CHANGED_CLANG_PATH = "/data/llvm-build/bin/clang"
# 你的静态分析工具路径
MIAYC_STATIC_PATH = "/home/qiuy/2025OS-proj248/static/miayc"
# 默认输出目录
DEFAULT_OUTPUT_DIR = Path("./asan_comparison_output")
# 默认最大线程数（可根据系统资源调整）
DEFAULT_MAX_WORKERS = 8
# --- 配置结束 ---


def run_command(
    command: list, cwd: Path = None, capture_output=True
) -> Tuple[bool, str, str]:
    """运行一个命令并检查其是否成功，返回(成功状态, stdout, stderr)"""
    cmd_str = " ".join(map(str, command))
    print(f"  Running: {cmd_str}")

    try:
        if capture_output:
            result = subprocess.run(
                command,
                check=True,
                capture_output=True,
                text=True,
                cwd=cwd,
            )
            stdout = result.stdout.strip()
            stderr = result.stderr.strip()

            if stdout:
                print(
                    f"  [STDOUT] {stdout[:100]}..."
                    if len(stdout) > 100
                    else f"  [STDOUT] {stdout}"
                )
            if stderr:
                print(
                    f"  [STDERR] {stderr[:100]}..."
                    if len(stderr) > 100
                    else f"  [STDERR] {stderr}"
                )

            return True, stdout, stderr
        else:
            # 直接显示输出，适用于长时间运行的命令
            result = subprocess.run(command, check=True, cwd=cwd)
            return True, "", ""

    except subprocess.CalledProcessError as e:
        print(f"  [ERROR] Command failed with exit code {e.returncode}")
        if capture_output:
            print(f"  [STDOUT]\n{e.stdout.strip()}")
            print(f"  [STDERR]\n{e.stderr.strip()}")
            return False, e.stdout.strip(), e.stderr.strip()
        return False, "", ""

    except FileNotFoundError:
        print(f"  [ERROR] Command not found: {command[0]}. Is the path correct?")
        return False, "", ""


def count_asan_instrumentation(file_path: Path) -> int:
    """计算LLVM IR文件中的ASan插桩函数调用数量"""
    if not file_path.exists():
        return 0
    # 匹配 __asan_init, __asan_load*, __asan_store*, __asan_report_* 等函数
    pattern = r"call void @__asan_(\w+)\("
    try:
        content = file_path.read_text()
        matches = re.findall(pattern, content)
        return len(matches)
    except Exception as e:
        print(f"  [ERROR] Could not read or parse file {file_path}: {e}")
        return 0


def process_file(
    input_ll: Path,
    output_dir: Path,
    skip_executables: bool = False,
    run_executables: bool = False,
    save_files: bool = False,
) -> Dict[str, any]:
    """处理单个.ll文件，执行编译、分析和对比

    参数:
        input_ll: 输入的.ll文件路径
        output_dir: 输出目录
        skip_executables: 如果为True，不会生成可执行文件，只统计插桩数量
        run_executables: 如果为True，会运行生成的可执行文件进行测试
        save_files: 如果为True，会保存生成的IR和可执行文件到输出目录

    返回: 包含插桩数量和测试结果的字典
    """
    print("-" * 60)
    print(f"Processing file: {input_ll.name}")

    # 为每个文件创建输出子目录
    file_output_dir = output_dir / input_ll.stem
    if save_files:
        file_output_dir.mkdir(parents=True, exist_ok=True)

    # 用于返回的插桩数量字典
    result = {
        "file_name": input_ll.name,
        "std_count": 0,
        "miayc_count": 0,
        "is_bad_sample": "bad" in input_ll.name.lower(),
        "is_good_sample": "good" in input_ll.name.lower(),
        "std_detected": False,
        "miayc_detected": False,
    }

    # 使用临时目录处理中间文件，除非需要保存
    with tempfile.TemporaryDirectory() as temp_dir_str:
        # 如果需要保存文件，使用实际输出目录；否则使用临时目录
        work_dir = file_output_dir if save_files else Path(temp_dir_str)

        # --- 1. 分析标准 Clang + ASan 的插桩数量 ---
        print(
            f"\n[1/3] Analyzing standard Clang + ASan instrumentation for {input_ll.name}..."
        )
        std_inst_ll = work_dir / f"{input_ll.stem}.std.inst.ll"

        # 生成插桩后的 .ll 文件
        cmd_std_ll = [
            CLANG_PATH,
            "-S",
            "-emit-llvm",
            "-fsanitize=address",
            "-O0",
            "-o",
            std_inst_ll,
            input_ll,
        ]
        success, _, _ = run_command(cmd_std_ll)
        if not success:
            print(f"  [FAIL] Could not generate standard instrumented LLVM IR.")
            return result

        # 统计插桩数量
        std_count = count_asan_instrumentation(std_inst_ll)
        result["std_count"] = std_count
        print(f"  - Standard ASan instrumentations: {std_count}")

        # --- 2. MIAYC 静态分析 + 定制 Clang + ASan 插桩数量 ---
        print(f"\n[2/3] Analyzing MIAYC + ASan instrumentation for {input_ll.name}...")
        miayc_meta_ll = work_dir / f"{input_ll.stem}.miayc.meta.ll"
        miayc_inst_ll = work_dir / f"{input_ll.stem}.miayc.inst.ll"

        # 运行静态分析器
        cmd_miayc_static = [
            MIAYC_STATIC_PATH,
            "-m",
            miayc_meta_ll,
            input_ll,
        ]
        success, _, _ = run_command(cmd_miayc_static)
        if not success:
            print(f"  [FAIL] MIAYC static analysis failed.")
            return result

        # 生成插桩后的 .ll 文件
        cmd_miayc_ll = [
            CHANGED_CLANG_PATH,
            "-S",
            "-emit-llvm",
            "-O0",
            "-fsanitize=address",
            "-o",
            miayc_inst_ll,
            miayc_meta_ll,
        ]
        success, _, _ = run_command(cmd_miayc_ll)
        if not success:
            print(f"  [FAIL] Could not generate MIAYC instrumented LLVM IR.")
            return result

        # 统计插桩数量
        miayc_count = count_asan_instrumentation(miayc_inst_ll)
        result["miayc_count"] = miayc_count
        print(f"  - MIAYC + ASan instrumentations: {miayc_count}")

        # 计算减少率
        if std_count > 0:
            reduction = std_count - miayc_count
            reduction_percent = (reduction / std_count) * 100
            print(
                f"  - Instrumentation reduction: {reduction} calls ({reduction_percent:.2f}%)"
            )

        # 如果不需要生成可执行文件，直接返回
        if skip_executables:
            return result

        # --- 3. 生成可执行文件（以及可选的运行测试） ---
        std_exe = work_dir / f"{input_ll.stem}.std.exe"
        miayc_exe = work_dir / f"{input_ll.stem}.miayc.exe"
        no_asan_exe = work_dir / f"{input_ll.stem}.std.no-asan.exe"

        # 编译无ASan可执行文件
        cmd_no_asan_exe = [
            CLANG_PATH,
            "-lm",
            "-O0",
            "-o",
            no_asan_exe,
            input_ll,
        ]
        success, _, _ = run_command(cmd_no_asan_exe)
        if not success:
            print(f"  [FAIL] Could not compile no ASan executable.")
            return result

        # 编译标准ASan可执行文件
        cmd_std_exe = [
            CLANG_PATH,
            "-lm",
            "-fsanitize=address",
            "-O0",
            "-o",
            std_exe,
            input_ll,
        ]
        success, _, _ = run_command(cmd_std_exe)
        if not success:
            print(f"  [FAIL] Could not compile standard executable.")
            return result

        # 编译MIAYC ASan可执行文件
        cmd_miayc_exe = [
            CHANGED_CLANG_PATH,
            "-lm",
            "-fsanitize=address",
            "-O0",
            "-o",
            miayc_exe,
            miayc_meta_ll,
        ]
        success, _, _ = run_command(cmd_miayc_exe)
        if not success:
            print(f"  [FAIL] Could not compile MIAYC executable.")
            return result

        # 保存文件路径到结果中
        if save_files:
            result["std_inst_ll_path"] = str(std_inst_ll)
            result["miayc_meta_ll_path"] = str(miayc_meta_ll)
            result["miayc_inst_ll_path"] = str(miayc_inst_ll)
            result["std_exe_path"] = str(std_exe)
            result["miayc_exe_path"] = str(miayc_exe)

            print(f"\nGenerated files saved to: {file_output_dir}")
            print(f"  - Standard ASan IR: {std_inst_ll}")
            print(f"  - MIAYC meta IR: {miayc_meta_ll}")
            print(f"  - MIAYC instrumented IR: {miayc_inst_ll}")
            print(f"  - Standard ASan executable: {std_exe}")
            print(f"  - MIAYC ASan executable: {miayc_exe}")

        # 如果需要运行可执行文件进行测试
        if run_executables:
            print(f"\n[3/3] Running executables to detect errors in {input_ll.name}...")

            # 设置环境变量以便容易检测ASan报错
            env = os.environ.copy()
            env["ASAN_OPTIONS"] = "exitcode=77:abort_on_error=1,detect_leaks=0"

            # 运行标准ASan可执行文件并检测错误
            print(f"  Running standard ASan executable...")
            try:
                subprocess.run([str(std_exe)], env=env, check=True, timeout=10)
                std_detected = False
                print(f"  - Standard ASan: No errors detected")
            except subprocess.CalledProcessError as e:
                std_detected = e.returncode != 0
                print(
                    f"  - Standard ASan: {'Error detected' if std_detected else f'Process failed with code {e.returncode}'}"
                )
            except subprocess.TimeoutExpired:
                print(f"  - Standard ASan: Process timed out after 5 seconds")
                std_detected = False

            # 运行MIAYC ASan可执行文件并检测错误
            print(f"  Running MIAYC ASan executable...")
            try:
                subprocess.run([str(miayc_exe)], env=env, check=True, timeout=10)
                miayc_detected = False
                print(f"  - MIAYC ASan: No errors detected")
            except subprocess.CalledProcessError as e:
                miayc_detected = e.returncode != 0
                print(
                    f"  - MIAYC ASan: {'Error detected' if miayc_detected else f'Process failed with code {e.returncode}'}"
                )
            except subprocess.TimeoutExpired:
                print(f"  - MIAYC ASan: Process timed out after 5 seconds")
                miayc_detected = False

            # 保存结果
            result["std_detected"] = std_detected
            result["miayc_detected"] = miayc_detected

            # 判断检测结果是否正确
            is_bad = result["is_bad_sample"]
            is_good = result["is_good_sample"]

            if is_bad or is_good:  # 如果是明确的测试样本
                std_correct = (is_bad and std_detected) or (
                    is_good and not std_detected
                )
                miayc_correct = (is_bad and miayc_detected) or (
                    is_good and not miayc_detected
                )

                result["std_correct"] = std_correct
                result["miayc_correct"] = miayc_correct

                print(
                    f"  - Standard ASan detection {'CORRECT' if std_correct else 'INCORRECT'} for {'BAD' if is_bad else 'GOOD'} sample"
                )
                print(
                    f"  - MIAYC ASan detection {'CORRECT' if miayc_correct else 'INCORRECT'} for {'BAD' if is_bad else 'GOOD'} sample"
                )
        else:
            print(
                "\n[3/3] Skipping execution test. Executables are ready for manual testing."
            )

    print("-" * 60)
    return result


def analyze_merged_results(results: List[Dict[str, any]], output_dir: Path):
    """分析合并后的结果并输出总结报告"""
    if not results:
        print("No results to analyze!")
        return

    # 基本统计
    total_files = len(results)
    total_std_count = sum(r["std_count"] for r in results)
    total_miayc_count = sum(r["miayc_count"] for r in results)

    # 样本分类统计
    bad_samples = [r for r in results if r["is_bad_sample"]]
    good_samples = [r for r in results if r["is_good_sample"]]
    unknown_samples = [
        r for r in results if not r["is_bad_sample"] and not r["is_good_sample"]
    ]

    # 输出总结报告
    print("\n" + "=" * 80)
    print("MERGED ANALYSIS RESULTS")
    print("=" * 80)
    print(f"Total files analyzed: {total_files}")
    print(f"  - Bad samples: {len(bad_samples)}")
    print(f"  - Good samples: {len(good_samples)}")
    print(f"  - Unclassified samples: {len(unknown_samples)}")
    print()

    print("INSTRUMENTATION STATISTICS:")
    print(f"Total Standard ASan instrumentations: {total_std_count}")
    print(f"Total MIAYC + ASan instrumentations: {total_miayc_count}")

    if total_std_count > 0:
        total_reduction = total_std_count - total_miayc_count
        total_reduction_percent = (total_reduction / total_std_count) * 100
        print(
            f"Total instrumentation reduction: {total_reduction} calls ({total_reduction_percent:.2f}%)"
        )

    # 如果进行了错误检测测试
    if "std_detected" in results[0]:
        print("\nERROR DETECTION STATISTICS:")

        # 计算混淆矩阵和性能指标
        std_metrics = calculate_metrics(
            [r["std_detected"] for r in bad_samples],
            [r["std_detected"] for r in good_samples],
        )
        miayc_metrics = calculate_metrics(
            [r["miayc_detected"] for r in bad_samples],
            [r["miayc_detected"] for r in good_samples],
        )

        # 打印标准ASan性能指标
        print("\nStandard ASan Performance Metrics:")
        print(f"  - True Positives (TP): {std_metrics['tp']}")
        print(f"  - False Positives (FP): {std_metrics['fp']}")
        print(f"  - True Negatives (TN): {std_metrics['tn']}")
        print(f"  - False Negatives (FN): {std_metrics['fn']}")
        print(f"  - Accuracy: {std_metrics['accuracy']:.4f}")
        print(f"  - Precision: {std_metrics['precision']:.4f}")
        print(f"  - Recall: {std_metrics['recall']:.4f}")
        print(f"  - F1 Score: {std_metrics['f1']:.4f}")

        # 打印MIAYC ASan性能指标
        print("\nMIAYC ASan Performance Metrics:")
        print(f"  - True Positives (TP): {miayc_metrics['tp']}")
        print(f"  - False Positives (FP): {miayc_metrics['fp']}")
        print(f"  - True Negatives (TN): {miayc_metrics['tn']}")
        print(f"  - False Negatives (FN): {miayc_metrics['fn']}")
        print(f"  - Accuracy: {miayc_metrics['accuracy']:.4f}")
        print(f"  - Precision: {miayc_metrics['precision']:.4f}")
        print(f"  - Recall: {miayc_metrics['recall']:.4f}")
        print(f"  - F1 Score: {miayc_metrics['f1']:.4f}")

        # 如果有运行检测正确性统计
        if "std_correct" in results[0]:
            std_correct = sum(1 for r in results if r.get("std_correct", False))
            miayc_correct = sum(1 for r in results if r.get("miayc_correct", False))

            print("\nOverall Detection Accuracy:")
            print(
                f"Standard ASan correct detections: {std_correct}/{total_files} ({std_correct/total_files*100:.2f}%)"
            )
            print(
                f"MIAYC ASan correct detections: {miayc_correct}/{total_files} ({miayc_correct/total_files*100:.2f}%)"
            )

            # 更详细的分类
            std_bad_correct = sum(1 for r in bad_samples if r.get("std_correct", False))
            std_good_correct = sum(
                1 for r in good_samples if r.get("std_correct", False)
            )
            miayc_bad_correct = sum(
                1 for r in bad_samples if r.get("miayc_correct", False)
            )
            miayc_good_correct = sum(
                1 for r in good_samples if r.get("miayc_correct", False)
            )

            print("\nDETAILED DETECTION ANALYSIS:")
            if bad_samples:
                print(f"Bad samples (should detect errors):")
                print(
                    f"  - Standard ASan: {std_bad_correct}/{len(bad_samples)} ({std_bad_correct/len(bad_samples)*100:.2f}%)"
                )
                print(
                    f"  - MIAYC ASan: {miayc_bad_correct}/{len(bad_samples)} ({miayc_bad_correct/len(bad_samples)*100:.2f}%)"
                )

            if good_samples:
                print(f"Good samples (should NOT detect errors):")
                print(
                    f"  - Standard ASan: {std_good_correct}/{len(good_samples)} ({std_good_correct/len(good_samples)*100:.2f}%)"
                )
                print(
                    f"  - MIAYC ASan: {miayc_good_correct}/{len(good_samples)} ({miayc_good_correct/len(good_samples)*100:.2f}%)"
                )

    # 保存详细结果到CSV文件
    csv_path = output_dir / "analysis_results.csv"

    # 决定CSV的列名
    fieldnames = [
        "file_name",
        "std_count",
        "miayc_count",
        "is_bad_sample",
        "is_good_sample",
    ]
    if "std_detected" in results[0]:
        fieldnames.extend(
            ["std_detected", "miayc_detected", "std_correct", "miayc_correct"]
        )

    with open(csv_path, "w", newline="") as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
        writer.writeheader()

        for result in results:
            # 只写入需要的字段
            filtered_result = {k: result[k] for k in fieldnames if k in result}
            writer.writerow(filtered_result)

    print(f"\nDetailed results saved to: {csv_path}")
    print("=" * 80)


def calculate_metrics(
    bad_detections: List[bool], good_detections: List[bool]
) -> Dict[str, float]:
    """
    计算各种性能指标，包括F1分数

    参数:
        bad_detections: 对bad样本的检测结果列表(True表示检测到错误)
        good_detections: 对good样本的检测结果列表(True表示检测到错误，这里应该为False)

    返回:
        包含各种性能指标的字典
    """
    # 计算TP, FP, TN, FN
    tp = sum(1 for det in bad_detections if det)  # 成功检测到bad样本中的错误
    fn = sum(1 for det in bad_detections if not det)  # 未能检测到bad样本中的错误
    fp = sum(1 for det in good_detections if det)  # 错误地检测到good样本中的"错误"
    tn = sum(
        1 for det in good_detections if not det
    )  # 正确地未检测到good样本中的"错误"

    # 计算基本指标
    accuracy = (tp + tn) / (tp + tn + fp + fn) if (tp + tn + fp + fn) > 0 else 0

    # 计算精确率 (Precision)
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0

    # 计算召回率 (Recall)
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0

    # 计算F1分数
    f1 = (
        2 * (precision * recall) / (precision + recall)
        if (precision + recall) > 0
        else 0
    )

    return {
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
        "accuracy": accuracy,
        "precision": precision,
        "recall": recall,
        "f1": f1,
    }


def main():
    parser = argparse.ArgumentParser(
        description="Analyze ASan instrumentation and test error detection in .ll files.",
        formatter_class=argparse.RawTextHelpFormatter,
    )
    parser.add_argument(
        "input_path",
        type=Path,
        help="Path to a single .ll file or a directory containing .ll files.",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help=f"Directory to store analysis results.\n(default: {DEFAULT_OUTPUT_DIR})",
    )
    parser.add_argument(
        "-j",
        "--jobs",
        type=int,
        default=DEFAULT_MAX_WORKERS,
        help=f"Number of parallel jobs to run.\n(default: {DEFAULT_MAX_WORKERS})",
    )
    parser.add_argument(
        "-t",
        "--test",
        action="store_true",
        help="Run executables to test error detection ('bad' samples should fail, 'good' samples should pass).",
    )
    parser.add_argument(
        "-m",
        "--merge-only",
        action="store_true",
        help="Only analyze instrumentation counts, don't generate executables (faster).",
    )
    parser.add_argument(
        "-s",
        "--save-files",
        action="store_true",
        help="Save all generated files (IR and executables) to output directory.",
    )
    args = parser.parse_args()

    input_path: Path = args.input_path
    output_dir: Path = args.output
    max_workers: int = args.jobs
    run_tests: bool = args.test
    merge_only: bool = args.merge_only
    save_files: bool = args.save_files

    # 参数冲突检查
    if run_tests and merge_only:
        print("[ERROR] Cannot use both --test and --merge-only options together.")
        sys.exit(1)

    output_dir.mkdir(parents=True, exist_ok=True)

    # 检查依赖工具是否存在
    for tool in [CLANG_PATH, CHANGED_CLANG_PATH, MIAYC_STATIC_PATH]:
        if (
            subprocess.run(["which", tool], capture_output=True).returncode != 0
            and not Path(tool).exists()
        ):
            print(
                f"[ERROR] Prerequisite tool not found: {tool}. Please check the path in the script's configuration section.",
                file=sys.stderr,
            )
            sys.exit(1)

    if not input_path.exists():
        print(f"[ERROR] Input path does not exist: {input_path}", file=sys.stderr)
        sys.exit(1)

    all_results = []

    if input_path.is_dir():
        print(f"Running in batch mode for directory: {input_path}")
        ll_files = sorted(list(input_path.glob("*.ll")))
        if not ll_files:
            print(f"[ERROR] No .ll files found in {input_path}", file=sys.stderr)
            sys.exit(1)

        print(
            f"Found {len(ll_files)} .ll files to process using {max_workers} parallel workers."
        )

        # 设置处理模式
        skip_executables = merge_only

        # 使用线程池并行处理文件
        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
            # 提交所有任务到线程池
            future_to_file = {
                executor.submit(
                    process_file,
                    ll_file,
                    output_dir,
                    skip_executables,
                    run_tests,
                    save_files,
                ): ll_file
                for ll_file in ll_files
            }

            # 收集结果
            for future in concurrent.futures.as_completed(future_to_file):
                ll_file = future_to_file[future]
                try:
                    result = future.result()
                    all_results.append(result)
                    print(f"Completed processing {ll_file.name}")
                except Exception as e:
                    print(f"Error processing {ll_file.name}: {e}")

        # 生成汇总分析报告
        analyze_merged_results(all_results, output_dir)

    elif input_path.is_file():
        if input_path.suffix != ".ll":
            print(
                f"[ERROR] Input file must be a .ll file, but got: {input_path.name}",
                file=sys.stderr,
            )
            sys.exit(1)
        print(f"Running in single file mode for: {input_path}")

        # 对于单个文件，默认保存所有文件，除非明确指定了merge-only
        save_this_file = not merge_only and not run_tests
        if save_this_file and not save_files:
            print("Single file mode: Generated files will be saved automatically.")
            save_files = True

        skip_executables = merge_only
        result = process_file(
            input_path, output_dir, skip_executables, run_tests, save_files
        )
        all_results.append(result)

        # 即使是单文件，也生成报告
        analyze_merged_results(all_results, output_dir)
    else:
        print(
            f"[ERROR] Input path is not a file or directory: {input_path}",
            file=sys.stderr,
        )
        sys.exit(1)

    print("\nAll tasks completed.")
    print(f"Analysis report is located at: {output_dir}/analysis_results.csv")
    if save_files:
        print(f"Generated files are saved in: {output_dir}")


if __name__ == "__main__":
    main()
