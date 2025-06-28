import pandas as pd
import seaborn as sns
import matplotlib.pyplot as plt


def plot_performance_report():
    """
    根据测试报告数据，生成并显示一个美观的分组条形图。
    """
    # 1. 准备数据
    # 将您的表格数据转换为Pandas DataFrame格式
    data = {
        "漏洞类型 (CWE)": [
            "CWE121\n(栈溢出)",
            "CWE122\n(堆溢出)",
            "CWE401\n(内存泄漏)",
            "CWE415\n(双重释放)",
            "平均提升",
            "CWE121\n(栈溢出)",
            "CWE122\n(堆溢出)",
            "CWE401\n(内存泄漏)",
            "CWE415\n(双重释放)",
            "平均提升",
        ],
        "对比工具": [
            "相比 Original ASan",
            "相比 Original ASan",
            "相比 Original ASan",
            "相比 Original ASan",
            "相比 Original ASan",
            "相比 Valgrind",
            "相比 Valgrind",
            "相比 Valgrind",
            "相比 Valgrind",
            "相比 Valgrind",
        ],
        "性能提升 (%)": [
            25.38,
            28.31,
            24.43,
            32.30,
            27.60,
            121.02,
            141.51,
            131.82,
            134.85,
            132.30,
        ],
    }
    df = pd.DataFrame(data)

    # 2. 设置绘图风格
    # 使用Seaborn的美观主题和调色板
    sns.set_theme(style="whitegrid", palette="viridis")

    # 设置支持中文的字体 (在Linux上，请确保已安装如'wqy-zenhei'等中文字体)
    # 如果在Windows上，可以尝试 'Microsoft YaHei'
    try:
        plt.rcParams["font.sans-serif"] = ["Noto Sans CJK JP"]
        plt.rcParams["axes.unicode_minus"] = False  # 解决负号显示问题
    except Exception:
        print("警告: 未找到'SimHei'字体，中文可能无法正常显示。请安装中文字体。")

    # 3. 创建图表
    # 创建一个8x6英寸的图布
    plt.figure(figsize=(12, 7))

    # 使用seaborn创建分组条形图
    bar_plot = sns.barplot(
        data=df, x="漏洞类型 (CWE)", y="性能提升 (%)", hue="对比工具"
    )

    # 4. 美化图表
    # 在每个条形图上添加数据标签
    for container in bar_plot.containers:
        bar_plot.bar_label(container, fmt="%.2f%%", fontsize=10, padding=3)

    # 设置标题和坐标轴标签
    plt.title("MIAYC 动态分析器性能提升对比", fontsize=16, weight="bold", pad=20)
    plt.xlabel("漏洞类型 (CWE)", fontsize=12)
    plt.ylabel("性能提升百分比 (%)", fontsize=12)

    # 调整Y轴范围，给顶部的标签留出空间
    plt.ylim(0, df["性能提升 (%)"].max() * 1.15)

    # 优化图例
    plt.legend(title="对比工具", title_fontsize="11")

    # 优化布局，防止标签被截断
    plt.tight_layout()

    # 5. 显示并保存图表
    plt.savefig("performance_comparison.png", dpi=300)
    plt.show()


if __name__ == "__main__":
    plot_performance_report()
