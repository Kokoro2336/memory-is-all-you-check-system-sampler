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
    acc = float(re.search(r"Accuracy:\s+([\d.]+)%", text).group(1)) / 100.0
    prec = float(re.search(r"Precision:\s+([\d.]+)%", text).group(1)) / 100.0
    recall = float(re.search(r"Recall:\s+([\d.]+)%", text).group(1)) / 100.0
    f1 = float(re.search(r"F1-Score:\s+([\d.]+)", text).group(1))
    return tp, fp, tn, fn, acc, prec, recall, f1


def parse_log(filepath):
    with open(filepath, encoding="utf-8") as f:
        text = f.read()
    m = re.search(r"Elapsed \(wall clock\) time.*?:\s*([0-9:.\s]+)", text)
    if m:
        t = m.group(1).strip()
        if ":" in t:
            parts = t.split(":")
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
        elapsed -= config_time + gen_time
    m = re.search(r"Maximum resident set size \(kbytes\):\s*(\d+)", text)
    max_mem = float(m.group(1)) / 1024 if m else None
    return elapsed, max_mem


def parse_miayc_log(filepath):
    with open(filepath, encoding="utf-8") as f:
        text = f.read()
    m = re.search(r"Elapsed \(wall clock\) time.*?:\s*([0-9:.\s]+)", text)
    if m:
        t = m.group(1).strip()
        if ":" in t:
            parts = t.split(":")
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


def plot_metrics_subplot(ax, df, testset):
    """在指定的子图上绘制核心指标"""
    sns.set_theme(style="whitegrid")
    metrics_to_plot = ["Accuracy", "Precision", "Recall", "F1-Score"]
    df_melted = df.melt(
        id_vars="Checker",
        value_vars=metrics_to_plot,
        var_name="Metric",
        value_name="Score",
    )

    sns.barplot(
        ax=ax, data=df_melted, x="Metric", y="Score", hue="Checker", palette="viridis"
    )
    ax.set_title(f"Metrics on {testset}", fontsize=14, weight="bold")
    ax.set_xlabel(None)
    ax.set_ylabel("Score", fontsize=10)
    ax.set_ylim(0, 1.05)
    ax.tick_params(axis="x", rotation=15)
    for p in ax.patches:
        ax.annotate(
            f"{p.get_height():.2f}",
            (p.get_x() + p.get_width() / 2.0, p.get_height()),
            ha="center",
            va="center",
            fontsize=8,
            color="black",
            xytext=(0, 5),
            textcoords="offset points",
        )
    ax.get_legend().remove()


def plot_time_subplot(ax, df, testset):
    """在指定的子图上绘制时间消耗"""
    sns.set_theme(style="whitegrid")
    sns.barplot(
        ax=ax,
        data=df,
        x="Checker",
        y="Elapsed Time (s)",
        hue="Checker",
        palette="plasma",
        legend=False,
    )
    ax.set_title(f"Elapsed Time on {testset}", fontsize=14, weight="bold")
    ax.set_xlabel(None)
    ax.set_ylabel("Time (seconds)", fontsize=10)
    ax.tick_params(axis="x", rotation=15)
    for p in ax.patches:
        if p.get_height() > 0:
            ax.annotate(
                f"{p.get_height():.1f}s",
                (p.get_x() + p.get_width() / 2.0, p.get_height()),
                ha="center",
                va="bottom",
                fontsize=9,
            )


def plot_all_combined(all_dfs, testsets):
    """将所有测试集的图表合并到一张大图中"""
    if not all_dfs:
        return

    n_rows = len(testsets)
    fig, axes = plt.subplots(n_rows, 2, figsize=(16, n_rows * 5))
    fig.suptitle(
        "Overall Performance and Resource Usage Across All Testsets",
        fontsize=20,
        weight="bold",
    )

    for i, (df, testset) in enumerate(zip(all_dfs, testsets)):
        plot_metrics_subplot(axes[i, 0], df, testset)
        plot_time_subplot(axes[i, 1], df, testset)

    # 创建一个共享的图例
    handles, labels = axes[0, 0].get_legend_handles_labels()
    fig.legend(
        handles, labels, loc="upper right", title="Checker", bbox_to_anchor=(0.98, 0.95)
    )

    plt.tight_layout(rect=[0, 0, 0.9, 0.96])
    plt.savefig("all_testsets_combined.png", dpi=300)
    plt.close()


def plot_summary_radar(ax, avg_df, color_map):
    """在指定的子图上绘制平均指标雷达图"""
    metrics = ["Accuracy", "Precision", "Recall", "F1-Score"]
    labels = np.array(metrics)
    num_vars = len(labels)

    # 计算角度
    angles = np.linspace(0, 2 * np.pi, num_vars, endpoint=False).tolist()
    angles += angles[:1]  # 使图形闭合

    ax.set_theta_offset(np.pi / 2)
    ax.set_theta_direction(-1)

    ax.set_xticks(angles[:-1])
    ax.set_xticklabels(labels, fontsize=10)
    ax.set_rlabel_position(0)
    ax.set_ylim(0, 1.05)

    for i, row in avg_df.iterrows():
        checker_name = row["Checker"]
        if checker_name == "miayc_l1" or checker_name == "miayc_l2":
            continue
        color = color_map.get(checker_name)  # 使用传入的颜色
        stats = row[metrics].values.tolist()
        stats += stats[:1]  # 使图形闭合
        ax.plot(
            angles,
            stats,
            label=checker_name,
            linewidth=2,
            linestyle="solid",
            color=color,
        )
        ax.fill(angles, stats, alpha=0.25, color=color)

    ax.set_title("Average Metrics Radar", fontsize=14, weight="bold")


def plot_summary_combined(all_dfs, testsets):
    """绘制包含加权平均指标条形图和雷达图的组合图，并加上加权平均性能对比"""
    if not all_dfs:
        return

    metrics = ["Accuracy", "Precision", "Recall", "F1-Score"]
    checker_names = all_dfs[0]["Checker"].tolist()
    checker_weighted = {
        name: {"total": 0, **{m: 0 for m in metrics}, "Elapsed Time (s)": 0}
        for name in checker_names
    }

    for df in all_dfs:
        for _, row in df.iterrows():
            n = row["TP"] + row["FP"] + row["TN"] + row["FN"]  # 总样本数为权重
            name = row["Checker"]
            checker_weighted[name]["total"] += n
            for m in metrics:
                checker_weighted[name][m] += row[m] * n
            # 加权累计耗时
            if "Elapsed Time (s)" in row:
                checker_weighted[name]["Elapsed Time (s)"] += (
                    row["Elapsed Time (s)"] * n
                )

    avg_rows = []
    for name in checker_names:
        total = checker_weighted[name]["total"]
        if total == 0:
            continue
        avg_row = {"Checker": name}
        for m in metrics:
            avg_row[m] = checker_weighted[name][m] / total
        avg_row["Elapsed Time (s)"] = checker_weighted[name]["Elapsed Time (s)"] / total
        avg_rows.append(avg_row)
    avg_df = pd.DataFrame(avg_rows)

    fig = plt.figure(figsize=(22, 8))
    gs = fig.add_gridspec(1, 3, width_ratios=(1.2, 1, 0.8))

    # --- 左侧：条形图 ---
    ax0 = fig.add_subplot(gs[0])
    df_melted = avg_df.melt(
        id_vars="Checker",
        value_vars=metrics,
        var_name="Metric",
        value_name="Average Score",
    )
    sns.barplot(
        ax=ax0,
        data=df_melted,
        x="Metric",
        y="Average Score",
        hue="Checker",
        palette="viridis",
    )
    ax0.set_title(
        f"Weighted Average Performance Across All Testsets", fontsize=16, weight="bold"
    )
    ax0.set_xlabel("Metric", fontsize=12)
    ax0.set_ylabel("Weighted Average Score", fontsize=12)
    ax0.set_ylim(0, 1.05)
    for p in ax0.patches:
        ax0.annotate(
            f"{p.get_height():.2f}",
            (p.get_x() + p.get_width() / 2.0, p.get_height()),
            ha="center",
            va="center",
            fontsize=9,
            color="black",
            xytext=(0, 5),
            textcoords="offset points",
        )
    handles, labels = ax0.get_legend_handles_labels()
    color_map = {
        label: handle.get_facecolor() for label, handle in zip(labels, handles)
    }
    ax0.get_legend().remove()

    # --- 中间：雷达图 ---
    ax1 = fig.add_subplot(gs[1], polar=True)
    plot_summary_radar(ax1, avg_df, color_map)

    # --- 右侧：加权平均性能对比 ---
    ax2 = fig.add_subplot(gs[2])
    sns.barplot(
        ax=ax2,
        data=avg_df,
        x="Checker",
        y="Elapsed Time (s)",
        palette="plasma",
    )
    ax2.set_title("Weighted Avg. Analysis Time", fontsize=14, weight="bold")
    ax2.set_xlabel("Checker", fontsize=12)
    ax2.set_ylabel("Weighted Avg. Time (s)", fontsize=12)
    for p in ax2.patches:
        ax2.annotate(
            f"{p.get_height():.2f}",
            (p.get_x() + p.get_width() / 2.0, p.get_height()),
            ha="center",
            va="center",
            fontsize=9,
            color="black",
            xytext=(0, 5),
            textcoords="offset points",
        )

    # 创建一个共享的图例
    fig.legend(
        handles, labels, loc="upper right", title="Checker", bbox_to_anchor=(0.98, 0.95)
    )

    plt.tight_layout()
    plt.savefig("all_testsets_summary_combined.png", dpi=300)
    plt.close()


# --- Main Execution ---
if __name__ == "__main__":
    all_dfs_map = {}
    for testset in testsets:
        rows = []
        base_dir = f"./{testset}"
        for key, (analysis_file, log_file, name) in checker_map.items():
            analysis_path = os.path.join(base_dir, analysis_file)
            log_path = os.path.join(base_dir, log_file) if log_file else None

            if not os.path.exists(analysis_path):
                continue

            try:
                tp, fp, tn, fn, acc, prec, recall, f1 = parse_analysis_output(
                    analysis_path
                )
            except Exception:
                continue

            elapsed, max_mem = None, None
            if log_file and log_path and os.path.exists(log_path):
                elapsed, max_mem = parse_log(log_path)
            elif "miayc" in key and os.path.exists(analysis_path):
                elapsed, max_mem = parse_miayc_log(analysis_path)

            rows.append(
                {
                    "Checker": name,
                    "Accuracy": acc,
                    "Precision": prec,
                    "Recall": recall,
                    "F1-Score": f1,
                    "Elapsed Time (s)": elapsed,
                    "Max Memory (MB)": max_mem,
                    "TP": tp,
                    "FP": fp,
                    "TN": tn,
                    "FN": fn,
                }
            )

        if rows:
            df = pd.DataFrame(rows)
            all_dfs_map[testset] = df
            print(f"数据已为 {testset} 加载。")
        else:
            print(f"{testset} 没有可用数据。")

    # 按照 testsets 列表的顺序准备 all_dfs，并过滤掉没有数据的testset
    valid_testsets = [ts for ts in testsets if ts in all_dfs_map]
    all_dfs = [all_dfs_map[ts] for ts in valid_testsets]

    # 生成总表和合并图
    if all_dfs:
        plot_summary_combined(all_dfs, valid_testsets)
        print("总览组合图表已生成: all_testsets_summary_combined.png")
        plot_all_combined(all_dfs, valid_testsets)
        print("所有测试集的合并图已生成: all_testsets_combined.png")
    else:
        print("没有足够的数据来生成任何图表。")
