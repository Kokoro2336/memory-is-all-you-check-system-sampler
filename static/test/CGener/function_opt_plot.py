import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
import sys
import os


def analyze_and_plot(file_pair, size_name, output_dir):
    """
    对单个规模的优化前后数据进行分析和绘图。
    """
    try:
        # 使用 pandas 读取数据
        df_no_opt = pd.read_csv(file_pair["no_opt"])
        df_opt = pd.read_csv(file_pair["opt"])
    except FileNotFoundError as e:
        print(f"Error: Cannot find file {e.filename}", file=sys.stderr)
        return

    # --- 1. 量化分析 ---
    stats_no_opt = df_no_opt["total_symbols"].describe()
    stats_opt = df_opt["total_symbols"].describe()

    # 计算优化带来的状态复杂度增长率
    mean_increase = (
        ((stats_opt["mean"] - stats_no_opt["mean"]) / stats_no_opt["mean"]) * 100
        if stats_no_opt["mean"] > 0
        else float("inf")
    )
    max_increase = (
        ((stats_opt["max"] - stats_no_opt["max"]) / stats_no_opt["max"]) * 100
        if stats_no_opt["max"] > 0
        else float("inf")
    )

    print("-" * 60)
    print(f"Analysis for Program Size: {size_name.upper()}")
    print("-" * 60)
    print("\n--- Statistics (Inlining OFF) ---")
    print(stats_no_opt)
    print("\n--- Statistics (Inlining ON) ---")
    print(stats_opt)
    print("\n--- Impact of Inlining ---")
    print(f"Average state size increase: {mean_increase:.2f}%")
    print(f"Maximum state size increase: {max_increase:.2f}%")
    print("-" * 60 + "\n")

    # --- 2. 可视化 ---
    # 设置 Seaborn 风格
    sns.set_theme(style="whitegrid")
    fig, axes = plt.subplots(
        1, 2, figsize=(20, 8), gridspec_kw={"width_ratios": [2, 1]}
    )
    fig.suptitle(
        f"State Complexity Comparison for {size_name.capitalize()} Program",
        fontsize=22,
        weight="bold",
    )

    # 图1: 散点图，展示状态演变过程
    sns.scatterplot(
        ax=axes[0],
        x=df_no_opt.index,
        y=df_no_opt["total_symbols"],
        color="orangered",
        alpha=0.7,
        s=20,
        label="Inlining Off",
    )
    sns.scatterplot(
        ax=axes[0],
        x=df_opt.index,
        y=df_opt["total_symbols"],
        color="dodgerblue",
        alpha=0.7,
        s=20,
        label="Inlining On",
    )
    axes[0].set_title("State Size Evolution over Analysis Steps", fontsize=16)
    axes[0].set_xlabel("Analysis Step", fontsize=14)
    axes[0].set_ylabel("Total Symbols in State", fontsize=14)
    axes[0].legend(fontsize=12)
    axes[0].grid(True, which="both", linestyle="--", linewidth=0.5)

    # 图2: 箱形图，展示状态大小的整体分布
    # 准备数据用于箱形图
    plot_data = pd.concat(
        [
            df_no_opt[["total_symbols"]].assign(Mode="Inlining Off"),
            df_opt[["total_symbols"]].assign(Mode="Inlining On"),
        ]
    )
    sns.boxplot(
        ax=axes[1],
        x="Mode",
        y="total_symbols",
        data=plot_data,
        palette=["salmon", "skyblue"],
    )
    sns.stripplot(
        ax=axes[1],
        x="Mode",
        y="total_symbols",
        data=plot_data,
        color=".25",
        size=3,
        alpha=0.3,
    )  # 添加抖动点
    axes[1].set_title("Distribution of State Sizes", fontsize=16)
    axes[1].set_xlabel("")
    axes[1].set_ylabel("Total Symbols in State", fontsize=14)
    axes[1].grid(True, axis="y", linestyle="--", linewidth=0.5)

    plt.tight_layout(rect=[0, 0.03, 1, 0.95])

    # 保存图表
    output_path = os.path.join(output_dir, f"comparison_{size_name}.png")
    plt.savefig(output_path, dpi=300, bbox_inches="tight")
    print(f"Plot saved to {output_path}")
    plt.close(fig)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(f"Usage: python {sys.argv[0]} <data_directory>")
        sys.exit(1)

    data_dir = sys.argv[1]
    output_dir = "analysis_plots"
    os.makedirs(output_dir, exist_ok=True)

    # --- 自动配对文件 ---
    # 你可以根据你的文件名模式修改这里的逻辑
    # 这个逻辑会查找包含 'opt'/'no_opt' 和 'small'/'medium'/'large' 的文件
    files = [f for f in os.listdir(data_dir) if f.endswith(".csv")]
    file_pairs = {}

    for f in files:
        key = "unknown"
        if "small" in f:
            key = "small"
        elif "medium" in f:
            key = "medium"
        elif "large" in f:
            key = "large"
        # 如果没有规模信息，就用数字部分作为key
        elif any(char.isdigit() for char in f):
            key = "".join(filter(str.isdigit, f))

        if key not in file_pairs:
            file_pairs[key] = {}

        if "no_opt" in f:
            file_pairs[key]["no_opt"] = os.path.join(data_dir, f)
        elif "opt" in f:
            file_pairs[key]["opt"] = os.path.join(data_dir, f)

    if not file_pairs:
        print(
            "Error: Could not find or pair any data files in the specified directory."
        )
        print(
            "Please ensure files are named like 'function_opt_small.csv' and 'function_no_opt_small.csv'"
        )
        sys.exit(1)

    for size_name, pair in file_pairs.items():
        if "opt" in pair and "no_opt" in pair:
            analyze_and_plot(pair, size_name, output_dir)
        else:
            print(
                f"Warning: Could not find a matching pair for size '{size_name}'. Skipping."
            )
