import re
import os
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
import numpy as np

# 测试集列表
testsets = [
    "CWE121",
    "CWE122",
    "CWE401",
    "CWE415",
    "CWE416",
]

# checker文件名映射
checker_map = {
    "cppcheck": ("cppcheck_analysis.output", "cppcheck_generation.log", "Cppcheck"),
    "csa": ("csa_analysis.output", "csa_generation.log", "CSA"),
    "miayc_l1": ("miayc_analysis_l1.output", None, "MI-AYC(l1)"),
    "miayc_l2": ("miayc_analysis_l2.output", None, "MI-AYC(l2)"),
    "miayc_l3": ("miayc_analysis_l3.output", None, "MI-AYC(l3)"),
}

def parse_analysis_output(filepath):
    with open(filepath, encoding="utf-8") as f:
        text = f.read()
    tp = int(re.search(r"True Positives \(TP\):\s+(\d+)", text).group(1))
    fp = int(re.search(r"False Positives \(FP\):\s+(\d+)", text).group(1))
    tn = int(re.search(r"True Negatives \(TN\):\s+(\d+)", text).group(1))
    fn = int(re.search(r"False Negatives \(FN\):\s+(\d+)", text).group(1))
    acc = float(re.search(r"Accuracy:\s+([\d.]+)%", text).group(1))
    prec = float(re.search(r"Precision:\s+([\d.]+)%", text).group(1))
    recall = float(re.search(r"Recall:\s+([\d.]+)%", text).group(1))
    f1 = float(re.search(r"F1-Score:\s+([\d.]+)", text).group(1))
    return tp, fp, tn, fn, acc, prec, recall, f1

def parse_log(filepath):
    with open(filepath, encoding="utf-8") as f:
        text = f.read()
    m = re.search(r"Elapsed \(wall clock\) time.*?:\s*([0-9:.\s]+)", text)
    if m:
        t = m.group(1).strip()
        if ':' in t:
            parts = t.split(':')
            if len(parts) == 3:
                elapsed = int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
            elif len(parts) == 2:
                elapsed = int(parts[0]) * 60 + float(parts[1])
            else:
                elapsed = float(parts[0])
        else:
            elapsed = float(t)
    else:
        elapsed = None
    config = re.search(r"Configuring done \(([\d.]+)s\)", text)
    gen = re.search(r"Generating done \(([\d.]+)s\)", text)
    config_time = float(config.group(1)) if config else 0
    gen_time = float(gen.group(1)) if gen else 0
    if elapsed is not None:
        elapsed -= (config_time + gen_time)
    m = re.search(r"Maximum resident set size \(kbytes\):\s*(\d+)", text)
    max_mem = float(m.group(1)) / 1024 if m else None
    return elapsed, max_mem

def parse_miayc_log(filepath):
    with open(filepath, encoding="utf-8") as f:
        text = f.read()
    m = re.search(r"Elapsed \(wall clock\) time.*?:\s*([0-9:.\s]+)", text)
    if m:
        t = m.group(1).strip()
        if ':' in t:
            parts = t.split(':')
            if len(parts) == 3:
                elapsed = int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
            elif len(parts) == 2:
                elapsed = int(parts[0]) * 60 + float(parts[1])
            else:
                elapsed = float(parts[0])
        else:
            elapsed = float(t)
    else:
        elapsed = None
    m = re.search(r"Maximum resident set size \(kbytes\):\s*(\d+)", text)
    max_mem = int(m.group(1)) / 1024 if m else None
    return elapsed, max_mem

def plot_for_testset(testset, df):
    # 只保留需要的指标
    metrics = ["Accuracy", "Precision", "Recall", "F1-Score", "Elapsed Time (s)"]
    plot_df = df.copy()

    # 针对每个属性，自动计算最大放大倍数，使最大值接近填满图（如100）
    max_target = 100  # 目标最大高度
    scale_factors = {}
    for col in metrics:
        col_max = plot_df[col].max()
        if pd.notnull(col_max) and col_max > 0:
            factor = max_target / col_max
        else:
            factor = 1
        scale_factors[col] = factor
        plot_df[col] = plot_df[col].apply(lambda v: v * factor if pd.notnull(v) else v)

    # 按属性为x轴，每个工具为一根bar（不同工具用不同颜色）
    plot_df_melt = plot_df.melt(id_vars=["Checker"], value_vars=metrics, var_name="Metric", value_name="Score")
    plt.figure(figsize=(2.2 * len(metrics) + 2, 7))
    ax = sns.barplot(data=plot_df_melt, x="Metric", y="Score", hue="Checker")

    # 在每个bar顶部竖直写上数值（显示原始值和放大后值）
    for p, (_, row) in zip(ax.patches, plot_df_melt.iterrows()):
        height = p.get_height()
        orig_val = row['Score'] / scale_factors[row['Metric']] if scale_factors[row['Metric']] != 0 else 0
        if not np.isnan(height):
            ax.annotate(f'{orig_val:.2f}',
                        (p.get_x() + p.get_width() / 2., height),
                        ha='center', va='bottom', fontsize=10, rotation=90, xytext=(0, 2), textcoords='offset points')

    ax.set_ylabel("")
    ax.set_xlabel("")
    ax.set_title(f"{testset} 主要属性对比", fontsize=16, pad=15)
    ax.tick_params(axis='y', left=False, labelleft=False)  # 去掉y轴刻度
    ax.tick_params(axis='x', labelrotation=0)
    ax.spines['left'].set_visible(False)
    ax.spines['right'].set_visible(False)
    ax.spines['top'].set_visible(False)
    plt.legend(title="Checker", loc="upper right")
    plt.tight_layout()
    plt.savefig(f"{testset}_metrics_bar.png")
    plt.close()

for testset in testsets:
    rows = []
    base_dir = f"./{testset}"
    for key, (analysis_file, log_file, name) in checker_map.items():
        analysis_path = os.path.join(base_dir, analysis_file)
        log_path = os.path.join(base_dir, log_file) if log_file else None
        if not os.path.exists(analysis_path):
            continue
        try:
            tp, fp, tn, fn, acc, prec, recall, f1 = parse_analysis_output(analysis_path)
        except Exception:
            continue
        if log_file and log_path and os.path.exists(log_path):
            elapsed, max_mem = parse_log(log_path)
        elif os.path.exists(analysis_path):
            elapsed, max_mem = parse_miayc_log(analysis_path)
        else:
            elapsed, max_mem = None, None
        rows.append({
            "Checker": name,
            "Accuracy": acc,
            "Precision": prec,
            "Recall": recall,
            "F1-Score": f1,
            "Elapsed Time (s)": elapsed,
            "Max Memory (MB)": max_mem,
            "TP": tp, "FP": fp, "TN": tn, "FN": fn
        })
    if rows:

        for row in rows:
            for key, value in row.items():
                print(f"{key}: {value}, ")
            print("\n")

        df = pd.DataFrame(rows)
        plot_for_testset(testset, df)
        print(f"图表已生成: {testset}_all_metrics_radar.png")
    else:
        print(f"{testset} 没有可用数据，未生成图表。")