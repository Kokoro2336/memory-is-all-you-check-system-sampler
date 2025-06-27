import pandas as pd
import matplotlib.pyplot as plt
import numpy as np
import os
import re

# 读取基础测试结果CSV文件
basic_df = pd.read_csv("basic_test_results_from_md.csv")

# 读取汇总测试结果CSV文件
summary_df = pd.read_csv("summary_results_from_md.csv")

# 创建输出目录
os.makedirs("comparison_charts", exist_ok=True)

# 函数：清除测试用例名称中的特殊字符
def clean_test_case_name(name):
    # 移除反引号
    name = name.replace("`", "")
    # 移除文件名后缀
    name = name.replace(".c", "")
    return name.strip()

# 函数：绘制每个测试用例的详细对比图
def plot_basic_comparison():
    # 为每个测试用例创建图表
    test_cases = basic_df['测试用例'].unique()

    for test_case in test_cases:
        # 清理测试用例名称
        clean_name = clean_test_case_name(test_case)
        
        case_df = basic_df[basic_df['测试用例'] == test_case]
        tools = case_df['工具'].tolist()
        
        # 创建图表
        fig, axes = plt.subplots(2, 2, figsize=(15, 12))
        fig.suptitle(f'{clean_name} - Checker Comparsion', fontsize=16, fontweight='bold')
        
        # 设置颜色
        colors = {
            "MIAYC": "#1f77b4",     # 蓝色
            "Cppcheck": "#ff7f0e",  # 橙色
            "CppCheck": "#ff7f0e",  # 橙色 (处理可能的拼写不一致)
            "CSA": "#2ca02c",       # 绿色
            "Clang Static Analyzer": "#2ca02c"  # 绿色
        }
        
        # 1. TP值对比
        ax1 = axes[0, 0]
        tool_colors = [colors.get(tool, "#d62728") for tool in tools]
        tp_bars = ax1.bar(tools, case_df['TP'], color=tool_colors, width=0.6)
        ax1.set_title('TP', fontsize=12, fontweight='bold')
        ax1.set_ylabel('数量', fontsize=10)
        ax1.set_ylim(0, max(case_df['预期错误数']) * 1.3)
        ax1.grid(axis='y', linestyle='--', alpha=0.7)
        
        # 在条形图上添加数值标签
        for i, bar in enumerate(tp_bars):
            height = bar.get_height()
            expected = case_df.iloc[i]['预期错误数']
            ax1.text(bar.get_x() + bar.get_width()/2., height + 0.5,
                     f'{height}/{expected}',
                     ha='center', va='bottom', fontsize=10, fontweight='bold')
        
        # 2. FP值对比
        ax2 = axes[0, 1]
        fp_bars = ax2.bar(tools, case_df['FP'], color=tool_colors, width=0.6)
        ax2.set_title('FP', fontsize=12, fontweight='bold')
        ax2.set_ylabel('数量', fontsize=10)
        ax2.set_ylim(0, max(case_df['FP']) * 1.5 + 1)
        ax2.grid(axis='y', linestyle='--', alpha=0.7)
        
        # 在条形图上添加数值标签
        for bar in fp_bars:
            height = bar.get_height()
            ax2.text(bar.get_x() + bar.get_width()/2., height + 0.1,
                     f'{height}', ha='center', va='bottom', fontsize=10, fontweight='bold')
        
        # 3. 耗时对比
        ax3 = axes[1, 0]
        time_bars = ax3.bar(tools, case_df['耗时(s)'], color=tool_colors, width=0.6)
        ax3.set_title('Collapsed Time(s)', fontsize=12, fontweight='bold')
        ax3.set_ylabel('秒', fontsize=10)
        ax3.set_ylim(0, max(case_df['耗时(s)']) * 1.3)
        ax3.grid(axis='y', linestyle='--', alpha=0.7)
        
        # 在条形图上添加数值标签
        for bar in time_bars:
            height = bar.get_height()
            ax3.text(bar.get_x() + bar.get_width()/2., height + 0.01,
                     f'{height:.2f}', ha='center', va='bottom', fontsize=10, fontweight='bold')
        
        # 4. 内存消耗对比
        ax4 = axes[1, 1]
        mem_bars = ax4.bar(tools, case_df['最大内存(MB)'], color=tool_colors, width=0.6)
        ax4.set_title('Max Memory Cost(MB)', fontsize=12, fontweight='bold')
        ax4.set_ylabel('MB', fontsize=10)
        ax4.set_ylim(0, max(case_df['最大内存(MB)']) * 1.3)
        ax4.grid(axis='y', linestyle='--', alpha=0.7)
        
        # 在条形图上添加数值标签
        for bar in mem_bars:
            height = bar.get_height()
            ax4.text(bar.get_x() + bar.get_width()/2., height + 1,
                     f'{height:.2f}', ha='center', va='bottom', fontsize=10, fontweight='bold')
        
        # 添加图例
        legend_labels = [plt.Rectangle((0,0),1,1, color=colors[t]) for t in set(tools)]
        fig.legend(legend_labels, set(tools), 
                   loc='lower center', 
                   ncol=3, 
                   bbox_to_anchor=(0.5, 0.02),
                   fontsize=12)
        
        # 调整布局
        plt.tight_layout(rect=[0, 0.05, 1, 0.96])
        
        # 保存图表
        filename = clean_name + "_detailed_comparison.png"
        plt.savefig(f"comparison_charts/{filename}", dpi=300, bbox_inches='tight')
        plt.close()
    
    print("详细对比图表生成完成！保存在 comparison_charts 目录中")

# 函数：绘制汇总性能对比图
def plot_summary_comparison():
    # 转换百分比值为浮点数
    summary_df['精确率'] = summary_df['精确率'].str.replace('%', '').astype(float) / 100
    summary_df['召回率'] = summary_df['召回率'].str.replace('%', '').astype(float) / 100
    
    # 创建图表
    fig, axes = plt.subplots(3, 2, figsize=(18, 18))
    fig.suptitle('Summary Comparison', fontsize=20, fontweight='bold')
    
    # 设置颜色
    colors = {
        "MIAYC (自研)": "#1f77b4",     # 蓝色
        "Cppcheck": "#ff7f0e",        # 橙色
        "Clang Static Analyzer": "#2ca02c"  # 绿色
    }
    
    tools = summary_df['工具'].tolist()
    tool_colors = [colors.get(tool, "#d62728") for tool in tools]
    
    # 1. 精确率对比
    ax1 = axes[0, 0]
    prec_bars = ax1.bar(tools, summary_df['精确率'], color=tool_colors, width=0.6)
    ax1.set_title('Precision', fontsize=14, fontweight='bold')
    ax1.set_ylabel('百分比', fontsize=12)
    ax1.set_ylim(0, 1.1)
    ax1.grid(axis='y', linestyle='--', alpha=0.7)
    
    # 在条形图上添加数值标签
    for bar in prec_bars:
        height = bar.get_height()
        ax1.text(bar.get_x() + bar.get_width()/2., height + 0.02,
                 f'{height:.2%}', ha='center', va='bottom', fontsize=12, fontweight='bold')
    
    # 2. 召回率对比
    ax2 = axes[0, 1]
    recall_bars = ax2.bar(tools, summary_df['召回率'], color=tool_colors, width=0.6)
    ax2.set_title('Recall', fontsize=14, fontweight='bold')
    ax2.set_ylabel('百分比', fontsize=12)
    ax2.set_ylim(0, 1.1)
    ax2.grid(axis='y', linestyle='--', alpha=0.7)
    
    # 在条形图上添加数值标签
    for bar in recall_bars:
        height = bar.get_height()
        ax2.text(bar.get_x() + bar.get_width()/2., height + 0.02,
                 f'{height:.2%}', ha='center', va='bottom', fontsize=12, fontweight='bold')
    
    # 3. F1-Score对比
    ax3 = axes[1, 0]
    f1_bars = ax3.bar(tools, summary_df['F1-Score'], color=tool_colors, width=0.6)
    ax3.set_title('F1-Score', fontsize=14, fontweight='bold')
    ax3.set_ylabel('分数', fontsize=12)
    ax3.set_ylim(0, 1.1)
    ax3.grid(axis='y', linestyle='--', alpha=0.7)
    
    # 在条形图上添加数值标签
    for bar in f1_bars:
        height = bar.get_height()
        ax3.text(bar.get_x() + bar.get_width()/2., height + 0.02,
                 f'{height:.3f}', ha='center', va='bottom', fontsize=12, fontweight='bold')
    
    # 4. 总耗时对比
    ax4 = axes[1, 1]
    time_bars = ax4.bar(tools, summary_df['总耗时(s)'], color=tool_colors, width=0.6)
    ax4.set_title('Collapsed Time(s)', fontsize=14, fontweight='bold')
    ax4.set_ylabel('秒', fontsize=12)
    ax4.set_ylim(0, max(summary_df['总耗时(s)']) * 1.2)
    ax4.grid(axis='y', linestyle='--', alpha=0.7)
    
    # 在条形图上添加数值标签
    for bar in time_bars:
        height = bar.get_height()
        ax4.text(bar.get_x() + bar.get_width()/2., height + 0.05,
                 f'{height:.2f}', ha='center', va='bottom', fontsize=12, fontweight='bold')
    
    # 5. 最大内存消耗对比
    ax5 = axes[2, 0]
    mem_bars = ax5.bar(tools, summary_df['最大内存(MB)'], color=tool_colors, width=0.6)
    ax5.set_title('Max Memory Cost(MB)', fontsize=14, fontweight='bold')
    ax5.set_ylabel('MB', fontsize=12)
    ax5.set_ylim(0, max(summary_df['最大内存(MB)']) * 1.2)
    ax5.grid(axis='y', linestyle='--', alpha=0.7)
    
    # 在条形图上添加数值标签
    for bar in mem_bars:
        height = bar.get_height()
        ax5.text(bar.get_x() + bar.get_width()/2., height + 2,
                 f'{height:.2f}', ha='center', va='bottom', fontsize=12, fontweight='bold')
    
    # 移除多余的子图
    fig.delaxes(axes[2, 1])
    
    # 添加图例
    legend_labels = [plt.Rectangle((0,0),1,1, color=colors[t]) for t in tools]
    fig.legend(legend_labels, tools, 
               loc='lower center', 
               ncol=3, 
               bbox_to_anchor=(0.5, 0.02),
               fontsize=14)
    
    # 调整布局
    plt.tight_layout(rect=[0, 0.05, 1, 0.96])
    
    # 保存图表
    plt.savefig("comparison_charts/summary_performance_comparison.png", dpi=300, bbox_inches='tight')
    plt.close()
    
    print("汇总性能对比图表生成完成！保存在 comparison_charts 目录中")

# 主函数
def main():
    # 生成详细对比图
    plot_basic_comparison()
    
    # 生成汇总性能对比图
    plot_summary_comparison()
    
    print("所有图表生成完成！")

if __name__ == "__main__":
    main()