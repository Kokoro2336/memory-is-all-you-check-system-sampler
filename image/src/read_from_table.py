import re
import pandas as pd

def parse_md_table_from_doc(md_path):
    with open(md_path, encoding='utf-8') as f:
        lines = f.readlines()
    # 自动定位第一个表格（测试用例表）
    start, end = None, None
    for idx, line in enumerate(lines):
        if re.match(r'\|\s*测试用例\s*\|', line):
            start = idx + 2  # 跳过表头和分割线
        if start is not None and (line.strip() == "" or not line.strip().startswith("|")) and idx > start:
            end = idx
            break
    if start is None:
        raise ValueError("未找到测试用例表格起始行")
    if end is None:
        end = len(lines)
    data_lines = [l for l in lines[start:end] if l.strip().startswith('|')]
    table = []
    last_case = ''
    for line in data_lines:
        cells = [c.strip() for c in line.strip().split('|')[1:-1]]
        if not cells or len(cells) < 7:
            continue
        if cells[0]:
            last_case = cells[0].strip('`')
        else:
            cells[0] = last_case
        tp, total = [int(x) for x in re.findall(r'\d+', cells[2])]
        fp, fp_total = [int(x) for x in re.findall(r'\d+', cells[3])]
        row = {
            '测试用例': cells[0],
            '工具': cells[1],
            'TP': tp,
            '预期错误数': total,
            'FP': fp,
            'FP总数': fp_total,
            '耗时(s)': float(cells[4]),
            '最大内存(MB)': float(cells[5]),
            '备注': cells[6]
        }
        table.append(row)
    df1 = pd.DataFrame(table)

    # 自动定位第二个表格（分析与讨论表）
    summary_start, summary_end = None, None
    for idx, line in enumerate(lines):
        if re.match(r'\|\s*工具\s*\|', line) and "精确率" in line:
            summary_start = idx + 2  # 跳过表头和分割线
        if summary_start is not None and (line.strip() == "" or not line.strip().startswith("|")) and idx > summary_start:
            summary_end = idx
            break
    if summary_start is None:
        raise ValueError("未找到分析与讨论表格起始行")
    if summary_end is None:
        summary_end = len(lines)
    summary_lines = [l for l in lines[summary_start:summary_end] if l.strip().startswith('|')]
    summary_table = []
    for line in summary_lines:
        cells = [c.strip() for c in line.strip().split('|')[1:-1]]
        if not cells or len(cells) < 6:
            continue
        row = {
            '工具': cells[0],
            '精确率': cells[1],
            '召回率': cells[2],
            'F1-Score': cells[3],
            '总耗时(s)': cells[4],
            '最大内存(MB)': cells[5]
        }
        summary_table.append(row)
    df2 = pd.DataFrame(summary_table)

    return df1, df2

if __name__ == '__main__':
    df_case, df_summary = parse_md_table_from_doc('./MIAYC-static测试文档.md')
    df_case.to_csv('basic_test_results_from_md.csv', index=False)
    df_summary.to_csv('summary_results_from_md.csv', index=False)
    print("已生成 test_results_from_md.csv 和 summary_results_from_md.csv")