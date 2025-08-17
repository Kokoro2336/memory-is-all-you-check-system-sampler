# 统计报告中的所有错误数目
import re


def count_total_errors(file_path):
    total = 0
    try:
        with open(file_path, "r") as file:
            for line in file:
                if line.startswith("Total Errors :"):
                    # 提取数字并累加
                    match = re.search(r"\d+", line)
                    if match:
                        total += int(match.group())
    except FileNotFoundError:
        print(f"错误：文件 '{file_path}' 未找到")
    except Exception as e:
        print(f"处理文件时出错: {e}")
    return total


if __name__ == "__main__":
    import sys

    if len(sys.argv) != 2:
        print("使用方法: python script.py <文件名>")
        sys.exit(1)

    file_path = sys.argv[1]
    result = count_total_errors(file_path)
    print(f"文件中的总错误数: {result}")
