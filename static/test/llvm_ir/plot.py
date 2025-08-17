import pandas as pd
import seaborn as sns
import matplotlib.pyplot as plt
import os
import glob


def plot_combined_performance(summary_df, metrics_df, out_png):
    """
    Generates and saves a combined performance plot for all benchmarks.
    """
    if summary_df.empty or metrics_df.empty:
        print("Warning: No data to plot after combining all sources.")
        return

    # Sort data by benchmark name for consistent plotting order
    summary_df = summary_df.sort_values("benchmark").reset_index(drop=True)
    metrics_df = metrics_df.sort_values("benchmark").reset_index(drop=True)

    # Set theme and color palette
    sns.set_theme(style="whitegrid", context="talk")
    palette = sns.color_palette("Set2")

    # Create figure and subplots
    fig, (ax1, ax2) = plt.subplots(
        1, 2, figsize=(20, 8), gridspec_kw={"width_ratios": [3, 1]}
    )
    fig.suptitle("Overall Benchmark Performance Comparison", fontsize=22, y=1.03)

    # --- Left Plot: Execution Time Comparison (Grouped Bar Plot) ---
    sns.barplot(
        data=summary_df,
        x="benchmark",
        y="avg_time",
        hue="version",
        palette=palette,
        ax=ax1,
    )
    ax1.set_title("Execution Time Comparison")
    ax1.set_ylabel("Average Execution Time (s)")
    ax1.set_xlabel("Benchmark")
    ax1.legend(title="Version", loc="upper left")
    ax1.tick_params(axis="x", rotation=45)

    # Add value labels on top of bars
    for p in ax1.patches:
        height = p.get_height()
        if pd.notna(height):
            ax1.annotate(
                f"{height:.2f}s",
                (p.get_x() + p.get_width() / 2.0, height),
                ha="center",
                va="bottom",
                fontsize=9,
                xytext=(0, 5),
                textcoords="offset points",
            )

    # --- Right Plot: Miayc Improvement (Line Plot) ---
    imp_col = "overhead_reduction"
    if imp_col not in metrics_df.columns:
        print(f"Warning: Column '{imp_col}' not found in metrics. Skipping line plot.")
    else:
        sns.lineplot(
            data=metrics_df,
            x="benchmark",
            y=imp_col,
            marker="o",
            color=palette[2],
            linewidth=2.5,
            ax=ax2,
        )
        ax2.set_title("Miayc Performance Improvement")
        ax2.set_ylabel("Improvement Rate (%)")
        ax2.set_xlabel("Benchmark")
        ax2.grid(True, linestyle="--", alpha=0.6)
        ax2.tick_params(axis="x", rotation=45)

        # Add value labels to points
        for _, row in metrics_df.iterrows():
            ax2.annotate(
                f"{row[imp_col]:.2f}%",
                (row["benchmark"], row[imp_col]),
                textcoords="offset points",
                xytext=(0, 8),
                ha="center",
                fontsize=10,
            )

    plt.tight_layout(rect=[0, 0, 1, 0.98])
    plt.savefig(out_png, dpi=200, bbox_inches="tight")
    print(f"Combined plot saved to: {os.path.abspath(out_png)}")
    plt.close(fig)  # Close figure to free memory


def main():
    """
    Main function to scan directories, combine data, and generate a single plot.
    """
    base_dir = "/home/qiuy/2025OS-proj248/static/test/llvm_ir/performances"
    performance_dirs = glob.glob(os.path.join(base_dir, "*_performance"))

    if not performance_dirs:
        print(f"No '*_performance' directories found in {base_dir}.")
        return

    print(f"Found {len(performance_dirs)} performance directories. Combining data...")

    all_summaries = []
    all_metrics = []

    for perf_dir in performance_dirs:
        benchmark_name = os.path.basename(perf_dir).replace("_performance", "")
        summary_csv = os.path.join(perf_dir, "all_benchmarks_summary.csv")
        metrics_csv = os.path.join(perf_dir, "all_benchmarks_metrics.csv")

        if os.path.exists(summary_csv) and os.path.exists(metrics_csv):
            try:
                summary_df = pd.read_csv(summary_csv, comment="/")
                metrics_df = pd.read_csv(metrics_csv, comment="/")
                if not summary_df.empty:
                    all_summaries.append(summary_df)
                if not metrics_df.empty:
                    all_metrics.append(metrics_df)
                print(f"-> Successfully loaded data for {benchmark_name}")
            except Exception as e:
                print(f"Could not process files in {perf_dir}: {e}")
        else:
            print(f"Warning: Skipping {benchmark_name} due to missing CSV files.")

    if not all_summaries or not all_metrics:
        print("No data was loaded. Exiting.")
        return

    combined_summary = pd.concat(all_summaries, ignore_index=True)
    combined_metrics = pd.concat(all_metrics, ignore_index=True)

    out_png = os.path.join(base_dir, "all_benchmarks_performance.png")
    plot_combined_performance(combined_summary, combined_metrics, out_png)


if __name__ == "__main__":
    main()
