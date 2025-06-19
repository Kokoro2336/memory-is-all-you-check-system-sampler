import pandas as pd
import argparse
import os
import re

# 缓存已解析文件的函数映射，以避免重复读取和解析
FUNCTION_MAP_CACHE = {}


def _parse_c_file(file_path):
    if file_path in FUNCTION_MAP_CACHE:
        return FUNCTION_MAP_CACHE[file_path]

    try:
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            lines = f.read().splitlines()
    except FileNotFoundError:
        # 在 find_all_c_functions 中处理，这里返回空列表
        return []

    functions = []
    in_comment_block = False
    for i, line in enumerate(lines):
        stripped_line = line.strip()
        if not stripped_line:
            continue
        if stripped_line.startswith("/*"):
            in_comment_block = True
        if in_comment_block:
            if "*/" in stripped_line:
                in_comment_block = False
            continue
        if stripped_line.startswith("//") or stripped_line.startswith("#"):
            continue
        if re.match(r"^(if|for|while|switch|else|do|return)\b", stripped_line):
            continue
        if (
            "(" in stripped_line
            and ")" in stripped_line
            and not stripped_line.rstrip().endswith(";")
        ):
            func_match = re.search(r"(\w+)\s*\(", stripped_line)
            if not func_match:
                continue
            func_name = func_match.group(1)
            if func_name in ["if", "for", "while", "switch", "else", "do", "return"]:
                continue

            has_opening_brace = False
            if "{" in stripped_line:
                has_opening_brace = True
            else:
                for j in range(i + 1, min(i + 4, len(lines))):
                    next_line = lines[j].strip()
                    if (
                        not next_line
                        or next_line.startswith("//")
                        or next_line.startswith("#")
                    ):
                        continue
                    if "{" in next_line:
                        has_opening_brace = True
                        break
                    if ";" in next_line:
                        break
            if has_opening_brace:
                functions.append({"name": func_name, "start_line": i + 1})

    FUNCTION_MAP_CACHE[file_path] = functions
    return functions


def get_function_for_line(file_path, line_number):
    functions_in_file = _parse_c_file(file_path)
    if not functions_in_file:
        return "(global scope)"
    for func in reversed(functions_in_file):
        if line_number >= func["start_line"]:
            return func["name"]
    return "(global scope)"


def find_all_c_functions(base_dir):
    total_good_functions = 0
    total_bad_functions = 0
    print(f"\n正在从 {base_dir} 统计所有 'good' 和 'bad' 函数...")
    for root, _, files in os.walk(base_dir):
        for file in files:
            if file.endswith((".c")):
                full_path = os.path.join(root, file)
                functions = _parse_c_file(full_path)
                for func in functions:
                    func_name = func["name"]
                    if "_bad" in func_name:
                        total_bad_functions += 1
                    elif "good" in func_name:
                        total_good_functions += 1
    print(
        f"统计完成: 共找到 {total_bad_functions} 个 'bad' 函数和 {total_good_functions} 个 'good' 函数。"
    )
    return total_good_functions, total_bad_functions


def validate_report(csv_path, testcases_base_dir):
    try:
        df = pd.read_csv(csv_path)
    except FileNotFoundError:
        print(f"错误: 输入文件未找到: {csv_path}")
        return
    except pd.errors.EmptyDataError:
        return

    # 1. 统计测试集中的所有好坏函数作为基准
    total_good_functions, total_bad_functions = find_all_c_functions(testcases_base_dir)

    # 使用集合来跟踪已报告错误的唯一函数，避免重复计算
    tp_functions = set()
    fp_functions = set()
    other_errors = []

    print(f"\n正在分析 {len(df)} 个报告的错误...")
    for index, row in df.iterrows():
        relative_path = row["file"]
        line_num = int(row["line"])
        full_path = os.path.join(testcases_base_dir, relative_path)
        function_name = get_function_for_line(full_path, line_num)

        if function_name is None or function_name == "(global scope)":
            print(f"警告: 无法定位文件 {full_path} 或函数。跳过。")
            continue

        func_id = (full_path, function_name)
        is_bad_function = "_bad" in function_name
        is_good_function = "good" in function_name and not is_bad_function

        if is_bad_function:
            tp_functions.add(func_id)  # 添加到集合，自动处理重复项
        elif is_good_function:
            fp_functions.add(func_id)
        else:
            other_errors.append(row.to_dict())

    # 2. 基于唯一的函数计数来计算指标
    TP = len(tp_functions)
    FP = len(fp_functions)
    FN = total_bad_functions - TP  # 假阴性：本应报告但未报告的坏函数
    TN = total_good_functions - FP  # 真阴性：正确未报告的好函数

    # 3. 计算并打印详细的统计报告
    print("\n--- 静态分析结果评估报告 ---")
    print(f"\n基础统计 (Ground Truth):")
    print(f"  - 总计 'bad' 函数 (P: Positives): {total_bad_functions}")
    print(f"  - 总计 'good' 函数 (N: Negatives): {total_good_functions}")

    print(f"\n工具检测结果:")
    print(f"  - 真阳性 (TP): {TP:4d} (在 'bad' 函数中正确报告缺陷的函数数量)")
    print(f"  - 假阳性 (FP): {FP:4d} (在 'good' 函数中错误报告缺陷的函数数量)")
    print(f"  - 假阴性 (FN): {FN:4d} (未报告任何缺陷的 'bad' 函数数量)")
    print(f"  - 真阴性 (TN): {TN:4d} (正确地未报告任何缺陷的 'good' 函数数量)")

    # 计算核心指标，处理除以零的情况
    precision = TP / (TP + FP) if (TP + FP) > 0 else 0
    recall = TP / (TP + FN) if (TP + FN) > 0 else 0  # 也称为 TPR 或灵敏度
    fpr = FP / (FP + TN) if (FP + TN) > 0 else 0
    accuracy = (
        (TP + TN) / (total_good_functions + total_bad_functions)
        if (total_good_functions + total_bad_functions) > 0
        else 0
    )
    f1_score = (
        2 * (precision * recall) / (precision + recall)
        if (precision + recall) > 0
        else 0
    )

    print("\n性能指标:")
    print(f"  - 查准率 (Precision = TP / (TP+FP)): {precision:.2%}")
    print(f"  - 查全率 (Recall/TPR = TP / (TP+FN)): {recall:.2%}")
    print(f"  - 假阳性率 (FPR = FP / (FP+TN)): {fpr:.2%}")
    print(f"  - 准确率 (Accuracy = (TP+TN)/(P+N)): {accuracy:.2%}")
    print(f"  - F1-Score (综合指标): {f1_score:.4f}")


def main():
    parser = argparse.ArgumentParser(
        description="验证Cppcheck CSV报告并根据Juliet测试集结构计算详细的性能指标。"
    )
    parser.add_argument(
        "csv_file",
        help="由分析脚本生成的输入CSV报告文件的路径。",
    )
    parser.add_argument(
        "testsuite_dir",
        help="Juliet测试用例的根目录路径 (例如, '.../testcases/')。",
    )
    args = parser.parse_args()
    validate_report(args.csv_file, args.testsuite_dir)


if __name__ == "__main__":
    main()
