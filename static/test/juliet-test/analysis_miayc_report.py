import argparse
import os
import subprocess
import re
from tqdm import tqdm


def analyze_miayc_output(ir_dir):
    """
    遍历IR文件目录，运行miayc分析器，并根据结果生成评估报告。

    Args:
        ir_dir (str): 包含LLVM IR (.ll)文件的目录路径。
    """
    ir_files = []
    for root, _, files in os.walk(ir_dir):
        for file in files:
            if file.endswith(".ll"):
                ir_files.append(os.path.join(root, file))

    if not ir_files:
        print(f"错误: 在目录 '{ir_dir}' 中没有找到任何 .ll 文件。")
        return

    tp = 0  # 真阳性: bad文件, 报告了错误
    fp = 0  # 假阳性: good文件, 报告了错误
    tn = 0  # 真阴性: good文件, 未报告错误
    fn = 0  # 假阴性: bad文件, 未报告错误

    fp_files = []
    fn_files = []

    print(f"找到 {len(ir_files)} 个IR文件，开始分析...")

    # 使用tqdm创建进度条
    for file_path in tqdm(ir_files, desc="分析进度"):
        is_bad_file = "-bad.ll" in os.path.basename(file_path)

        command = ["/home/qiuy/2025OS-proj248/static/miayc", file_path, "-r"]

        try:
            # 执行miayc命令并捕获输出
            result = subprocess.run(
                command, capture_output=True, text=True, timeout=60  # 设置60秒超时
            )

            output = result.stdout

            # 使用正则表达式解析 "Total Errors"
            match = re.search(r"Total Errors\s*:\s*(\d+)", output)

            errors_found = False
            if match:
                error_count = int(match.group(1))
                if error_count > 0:
                    errors_found = True

            # 根据文件名和分析结果进行分类
            if is_bad_file:
                if errors_found:
                    tp += 1
                else:
                    fn += 1
                    fn_files.append(os.path.relpath(file_path, ir_dir))
            else:  # 是good文件
                if errors_found:
                    fp += 1
                    fp_files.append(os.path.relpath(file_path, ir_dir))
                else:
                    tn += 1

        except FileNotFoundError:
            print("\n错误: 'miayc' 命令未找到。请确保它已安装并在您的PATH中。")
            return
        except subprocess.TimeoutExpired:
            print(f"\n警告: 对文件 {file_path} 的分析超时。")
            # 超时可以根据需要计为FN或忽略
            if is_bad_file:
                fn += 1
                fn_files.append(f"{os.path.relpath(file_path, ir_dir)} (超时)")
        except Exception as e:
            print(f"\n处理文件 {file_path} 时发生未知错误: {e}")

    # --- 计算并打印报告 ---
    total_files = len(ir_files)
    total_positives = tp + fn
    total_negatives = tn + fp

    print("\n--- MI-AYC 分析评估报告 ---")
    print(f"\n总共分析文件数: {total_files}")
    print(f"  - 'bad' 文件 (应报毒): {total_positives}")
    print(f"  - 'good' 文件 (不应报毒): {total_negatives}")

    print("\n--- 混淆矩阵 ---")
    print(f"真阳性 (TP): {tp:4d} (正确检测出'bad'文件)")
    print(f"假阳性 (FP): {fp:4d} (将'good'文件误报为'bad')")
    print(f"真阴性 (TN): {tn:4d} (正确放行'good'文件)")
    print(f"假阴性 (FN): {fn:4d} (未能检测出'bad'文件)")

    # 计算性能指标
    accuracy = (tp + tn) / total_files if total_files > 0 else 0
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0
    f1_score = (
        2 * (precision * recall) / (precision + recall)
        if (precision + recall) > 0
        else 0
    )

    print("\n--- 性能指标 ---")
    print(f"准确率 (Accuracy): {accuracy:.2%}")
    print(f"查准率 (Precision): {precision:.2%}")
    print(f"查全率 (Recall):   {recall:.2%}")
    print(f"F1-Score:         {f1_score:.4f}")

    if fp_files:
        print("\n--- 假阳性 (FP) 文件列表 ---")
        for f in sorted(fp_files):
            print(f"  - {f}")

    if fn_files:
        print("\n--- 假阴性 (FN) 文件列表 ---")
        for f in sorted(fn_files):
            print(f"  - {f}")


def main():
    parser = argparse.ArgumentParser(
        description="运行miayc分析器并评估其在IR文件集上的准确度。"
    )
    parser.add_argument(
        "ir_dir",
        help="包含LLVM IR (.ll)文件的根目录。",
    )
    args = parser.parse_args()

    if not os.path.isdir(args.ir_dir):
        print(f"错误: 提供的路径 '{args.ir_dir}' 不是一个有效的目录。")
        return

    analyze_miayc_output(args.ir_dir)


if __name__ == "__main__":
    main()
