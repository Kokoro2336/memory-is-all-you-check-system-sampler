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

    # 针对每个属性，自动计算放大倍数，使每个属性的最大值填满该属性的y轴（每个属性独立归一化到100）
    scale_factors = {}
    for col in metrics:
        col_max = plot_df[col].max()
        if pd.notnull(col_max) and col_max > 0:
            factor = 100 / col_max
        else:
            factor = 1
        scale_factors[col] = factor
        plot_df[col] = plot_df[col].apply(lambda v: v * factor if pd.notnull(v) else v)

    # melt后，分属性分别设置y轴上限
    plot_df_melt = plot_df.melt(id_vars=["Checker"], value_vars=metrics, var_name="Metric", value_name="Score")
    orig_df_melt = df.melt(id_vars=["Checker"], value_vars=metrics, var_name="Metric", value_name="OrigScore")
    plot_df_melt["OrigScore"] = orig_df_melt["OrigScore"]

    # 按属性分面，每个属性一张子图，最大值填满
    g = sns.catplot(
        data=plot_df_melt,
        x="Checker", y="Score", hue="Checker",
        col="Metric", kind="bar",
        col_wrap=3, height=5, aspect=0.8, sharey=False, legend=False
    )
    for ax, metric in zip(g.axes.flatten(), metrics):
        # y轴最大值设为100
        ax.set_ylim(0, 105)
        # 在每个bar顶部写原始数值
        for p, orig in zip(ax.patches, plot_df_melt[plot_df_melt['Metric']==metric]['OrigScore']):
            height = p.get_height()
            if not np.isnan(height):
                ax.annotate(f'{orig:.2f}',
                            (p.get_x() + p.get_width() / 2., height),
                            ha='center', va='bottom', fontsize=10, rotation=90, xytext=(0, 8), textcoords='offset points')
        ax.set_ylabel("")
        ax.set_xlabel("")
        ax.set_title(metric, fontsize=14, pad=30)
        ax.tick_params(axis='y', left=False, labelleft=False)
        ax.spines['left'].set_visible(False)
        ax.spines['right'].set_visible(False)
        ax.spines['top'].set_visible(False)
    # 增大上下两行子图间距，补充主标题
    g.fig.subplots_adjust(hspace=1.0)
    g.fig.suptitle(f"{testset} Checkers Metric Comparison", fontsize=18, y=1.08)
    plt.tight_layout(rect=[0, 0, 1, 0.97])
    plt.savefig(f"{testset}_metrics_bar.png")
    plt.close()

def plot_summary_bar(df_list, testsets):
    # 汇总所有测试集的结果
    metrics = ["Accuracy", "Precision", "Recall", "F1-Score", "Elapsed Time (s)"]
    summary = {"Checker": [], "Accuracy": [], "Precision": [], "Recall": [], "F1-Score": [], "Elapsed Time (s)": []}
    # 统计 Cppcheck、CSA
    for checker in ["Cppcheck", "CSA"]:
        vals = {m: [] for m in metrics}
        for df in df_list:
            row = df[df["Checker"] == checker]
            if not row.empty:
                for m in metrics:
                    vals[m].append(row.iloc[0][m])
        summary["Checker"].append(checker)
        for m in metrics:
            summary[m].append(np.nanmean(vals[m]) if vals[m] else np.nan)
    # 统计 MIAYC（3个精度合并）
    vals = {m: [] for m in metrics}
    for df in df_list:
        miayc_rows = df[df["Checker"].str.startswith("MI-AYC")]
        for m in metrics:
            vals[m].extend(miayc_rows[m].tolist())
    summary["Checker"].append("MI-AYC (avg)")
    for m in metrics:
        summary[m].append(np.nanmean(vals[m]) if vals[m] else np.nan)
    # 画总表
    summary_df = pd.DataFrame(summary)
    # 每个属性独立归一化到最大为100
    scale_factors = {}
    for col in metrics:
        col_max = summary_df[col].max()
        if pd.notnull(col_max) and col_max > 0:
            factor = 100 / col_max
        else:
            factor = 1
        scale_factors[col] = factor
        summary_df[col] = summary_df[col].apply(lambda v: v * factor if pd.notnull(v) else v)
    # melt
    plot_df_melt = summary_df.melt(id_vars=["Checker"], value_vars=metrics, var_name="Metric", value_name="Score")
    orig_df_melt = pd.DataFrame(summary).melt(id_vars=["Checker"], value_vars=metrics, var_name="Metric", value_name="OrigScore")
    plot_df_melt["OrigScore"] = orig_df_melt["OrigScore"]
    # 分属性分面
    g = sns.catplot(
        data=plot_df_melt,
        x="Checker", y="Score", hue="Checker",
        col="Metric", kind="bar",
        col_wrap=3, height=5, aspect=0.8, sharey=False, legend=False
    )
    for ax, metric in zip(g.axes.flatten(), metrics):
        ax.set_ylim(0, 105)
        for p, orig in zip(ax.patches, plot_df_melt[plot_df_melt['Metric']==metric]['OrigScore']):
            height = p.get_height()
            if not np.isnan(height):
                ax.annotate(f'{orig:.2f}',
                            (p.get_x() + p.get_width() / 2., height),
                            ha='center', va='bottom', fontsize=10, rotation=90, xytext=(0, 8), textcoords='offset points')
        ax.set_ylabel("")
        ax.set_xlabel("")
        ax.set_title(metric, fontsize=14, pad=30)
        ax.tick_params(axis='y', left=False, labelleft=False)
        ax.spines['left'].set_visible(False)
        ax.spines['right'].set_visible(False)
        ax.spines['top'].set_visible(False)
    g.fig.subplots_adjust(hspace=1.0)
    g.fig.suptitle("All Testsets Checker Metric Comparison (Avg)", fontsize=18, y=1.08)
    plt.tight_layout(rect=[0, 0, 1, 0.97])
    plt.savefig("alltest_metrics_bar.png")
    plt.close()

all_dfs = []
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
        df = pd.DataFrame(rows)
        plot_for_testset(testset, df)  # 先生成每个测试集的图
        all_dfs.append(df)
        print(f"图表已生成: {testset}_metrics_bar.png")
    else:
        print(f"{testset} 没有可用数据，未生成图表。")

# 生成总表
if all_dfs:
    plot_summary_bar(all_dfs, testsets)
    print("总表已生成: alltest_metrics_bar.png")个测试集的图
        all_dfs.append(df)
        print(f"图表已生成: {testset}_metrics_bar.png")
    else:
        print(f"{testset} 没有可用数据，未生成图表。")

# 生成总表
if all_dfs:
    plot_summary_bar(all_dfs, testsets)
    print("总表已生成: alltest_metrics_bar.png")