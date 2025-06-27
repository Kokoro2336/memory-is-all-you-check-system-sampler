import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
import os
import numpy as np


# --- 原有的绘图函数 (保持不变) ---
def plot_performance_trends(
    csv_path, x_col, title_prefix, output_dir="plots", facet_col=None
):
    # ... (此函数代码与之前版本相同，此处省略) ...
    """
    从CSV文件读取数据并绘制性能趋势图。
    如果提供了 facet_col，则使用分面来展示次要变量的影响。
    """
    if not os.path.exists(csv_path):
        print(f"警告: 文件未找到 {csv_path}, 跳过绘图。")
        return

    df = pd.read_csv(csv_path)
    sns.set_theme(style="whitegrid", palette="muted")
    plt.rcParams["font.sans-serif"] = ["Noto Sans CJK JP"]
    plt.rcParams["axes.unicode_minus"] = False

    # 创建输出目录
    os.makedirs(output_dir, exist_ok=True)

    if facet_col and facet_col in df.columns:
        # --- 使用分面 (relplot) 来展示三个变量的关系 ---
        # 为 CPU 时间创建一个分面图
        g_cpu = sns.relplot(
            data=df,
            x=x_col,
            y="CPUTime_s",
            hue="Tool",
            col=facet_col,  # 按 facet_col 的值创建列子图
            kind="line",
            marker="o",
            height=6,
            aspect=1.2,
        )
        g_cpu.fig.suptitle(
            f"{title_prefix}: CPU 时间消耗", y=1.03, fontsize=18, weight="bold"
        )
        g_cpu.set_axis_labels(f"{x_col}", "CPU Time (seconds)")
        g_cpu.set_titles("分支深度 = {col_name}")
        cpu_filename = os.path.join(
            output_dir, f"{title_prefix.replace(' ', '_').lower()}_cpu_performance.png"
        )
        g_cpu.savefig(cpu_filename, dpi=300)
        print(f"分面图已保存到: {cpu_filename}")
        plt.close(g_cpu.fig)

        # 为最大内存创建一个分面图
        g_mem = sns.relplot(
            data=df,
            x=x_col,
            y="MaxMemory_MB",
            hue="Tool",
            col=facet_col,
            kind="line",
            marker="o",
            height=6,
            aspect=1.2,
        )
        g_mem.fig.suptitle(
            f"{title_prefix}: 最大内存占用", y=1.03, fontsize=18, weight="bold"
        )
        g_mem.set_axis_labels(f"{x_col}", "Max Memory (MB)")
        g_mem.set_titles("分支深度 = {col_name}")
        mem_filename = os.path.join(
            output_dir, f"{title_prefix.replace(' ', '_').lower()}_mem_performance.png"
        )
        g_mem.savefig(mem_filename, dpi=300)
        print(f"分面图已保存到: {mem_filename}")
        plt.close(g_mem.fig)

    else:
        # --- 对于只有两个变量的简单情况，使用原始方法 ---
        fig, axes = plt.subplots(1, 2, figsize=(20, 8))
        fig.suptitle(f"{title_prefix}: 性能分析", fontsize=18, weight="bold")

        # CPU 时间
        ax1 = axes[0]
        sns.lineplot(data=df, x=x_col, y="CPUTime_s", hue="Tool", marker="o", ax=ax1)
        ax1.set_title("CPU 时间消耗", fontsize=14)
        ax1.set_xlabel(f"{x_col}", fontsize=12)
        ax1.set_ylabel("CPU Time (seconds)", fontsize=12)
        ax1.legend(title="分析工具")

        # 最大内存
        ax2 = axes[1]
        sns.lineplot(data=df, x=x_col, y="MaxMemory_MB", hue="Tool", marker="o", ax=ax2)
        ax2.set_title("最大内存占用", fontsize=14)
        ax2.set_xlabel(f"{x_col}", fontsize=12)
        ax2.set_ylabel("Max Memory (MB)", fontsize=12)
        ax2.legend(title="分析工具")

        plt.tight_layout(rect=[0, 0, 1, 0.95])
        output_filename = os.path.join(
            output_dir, f"{title_prefix.replace(' ', '_').lower()}_performance.png"
        )
        plt.savefig(output_filename, dpi=300)
        print(f"图表已保存到: {output_filename}")
        plt.close(fig)


# --- 新增图表 1: 效率条形图 ---
def plot_throughput_bars(csv_path, x_col, title_prefix, output_dir="plots"):
    """
    计算并绘制“每秒处理代码行数”的效率条形图。
    """
    if not os.path.exists(csv_path):
        return  # 主函数已打印警告

    df = pd.read_csv(csv_path)

    # 计算新指标：每秒处理行数 (Lines Per Second)
    # 防止除以零的错误
    df["LPS"] = df.apply(
        lambda row: row["FileLines"] / row["CPUTime_s"] if row["CPUTime_s"] > 0 else 0,
        axis=1,
    )

    plt.figure(figsize=(16, 8))
    sns.barplot(data=df, x=x_col, y="LPS", hue="Tool")

    plt.title(f"{title_prefix}: 分析效率对比", fontsize=18, weight="bold")
    plt.xlabel(f"{x_col}", fontsize=12)
    plt.ylabel("分析效率 (代码行/秒)", fontsize=12)
    plt.xticks(rotation=45)
    plt.tight_layout()

    output_filename = os.path.join(
        output_dir, f"{title_prefix.replace(' ', '_').lower()}_throughput.png"
    )
    plt.savefig(output_filename, dpi=300)
    print(f"效率条形图已保存到: {output_filename}")
    plt.close()


# --- 新增图表 2: 性能热力图 (优化版) ---
def plot_performance_heatmap(
    csv_path, index_col, columns_col, title_prefix, output_dir="plots"
):
    """
    为CPU时间和内存绘制性能热力图，并智能处理文字标注以防重叠。
    """
    if not os.path.exists(csv_path):
        return

    df = pd.read_csv(csv_path)

    for metric, metric_name in [("CPUTime_s", "CPU时间"), ("MaxMemory_MB", "最大内存")]:
        # 为每个工具创建一个分面网格热力图
        g = sns.FacetGrid(
            df, col="Tool", height=6, aspect=1, sharex=False, sharey=False
        )

        def draw_heatmap(*args, **kwargs):
            data = kwargs.pop("data")
            # 使用 pivot_table 将长格式数据转换为适合热力图的宽格式
            pivot_data = data.pivot_table(
                index=index_col, columns=columns_col, values=metric
            )

            # --- 优化点 ---
            # 1. 如果热力图的格子太多，就关闭文字标注，防止重叠。
            #    否则，使用较小的字号进行标注。
            show_annotations = pivot_data.size < 40  # 当格子总数小于40时才显示数字
            annotation_kws = {"size": 8}  # 为标注设置一个较小的字号

            sns.heatmap(
                pivot_data,
                annot=show_annotations,  # 根据格子数量决定是否标注
                annot_kws=annotation_kws,  # 控制标注字体大小
                fmt=".2f",
                cmap="rocket_r",  # _r 表示反转色板，值越大颜色越浅
                linewidths=0.5,  # 添加格子间的线条
                **kwargs,
            )

        g.map_dataframe(draw_heatmap)
        g.fig.suptitle(
            f"{title_prefix}: {metric_name}热力图", y=1.05, fontsize=18, weight="bold"
        )
        g.set_axis_labels(f"{columns_col}", f"{index_col}")
        g.set_titles(col_template="{col_name}")

        output_filename = os.path.join(
            output_dir,
            f"{title_prefix.replace(' ', '_').lower()}_{metric.lower()}_heatmap.png",
        )
        g.savefig(output_filename, dpi=300)
        print(f"性能热力图已保存到: {output_filename}")
        plt.close(g.fig)


def main():
    # 定义报告文件和对应的绘图参数
    # 格式: "文件路径": (x轴列, 次要变量/分面列, 标题)
    reports_to_plot = {
        "reports/alias1_20.csv": ("num_aliases", "branch_depth", "指针别名影响"),
        "reports/function100_400.csv": (
            "num_functions",
            "branch_depth",
            "函数数量影响",
        ),
        "reports/branch1_8.csv": ("branch_depth", None, "分支深度影响"),
    }

    for path, (x_axis, facet_axis, title) in reports_to_plot.items():
        print(f"\n--- 正在处理: {title} ---")

        # 1. 生成传统的点线性能图
        plot_performance_trends(path, x_axis, title, facet_col=facet_axis)

        # 2. 生成效率条形图 (对所有报告都有意义)
        plot_throughput_bars(path, x_axis, title)

        # 3. 如果存在次要变量，生成热力图以分析交互效应
        if facet_axis:
            plot_performance_heatmap(
                path, index_col=facet_axis, columns_col=x_axis, title_prefix=title
            )


if __name__ == "__main__":
    main()
