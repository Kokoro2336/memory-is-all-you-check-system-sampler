import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
import numpy as np

# --- 1. Configuration and Loading ---
CSV_FILE_PATH = 'coverage_and_time_stats.csv'
TOTAL_BASIC_BLOCKS = 5579
# Use a professional and clear seaborn theme
sns.set_theme(style="whitegrid", palette="viridis", font_scale=1.1)

# --- 2. Load and Feature Engineering ---
try:
    df = pd.read_csv(CSV_FILE_PATH)
except FileNotFoundError:
    print(f"Error: File not found at '{CSV_FILE_PATH}'. Please ensure the path is correct.")
    exit()

# Calculate coverage percentage
df['Coverage (%)'] = (df['Avg Covered Basic Blocks'] / TOTAL_BASIC_BLOCKS) * 100

# Calculate marginal efficiency for the bar plot
df_sorted = df.sort_values(by=['Strategy', 'Step'])
df_sorted['New Blocks per Step Interval'] = df_sorted.groupby('Strategy')['Avg Covered Basic Blocks'].diff().fillna(df_sorted['Avg Covered Basic Blocks'])

# --- 3. Create 2x2 Visualization Matrix ---
fig, axes = plt.subplots(2, 2, figsize=(18, 14))
fig.suptitle('In-depth Analysis of Search Strategies: MPC vs. BFS vs. DFS', fontsize=20, weight='bold')

# --- Plot 1: Coverage vs. Steps ---
sns.lineplot(ax=axes[0, 0], data=df, x='Step', y='Coverage (%)', hue='Strategy', style='Strategy', markers=True, dashes=False, linewidth=2.5)
axes[0, 0].set_title('Coverage Growth Curve (vs. Steps)', fontsize=16)
axes[0, 0].set_xlabel('Analysis Steps', fontsize=12)
axes[0, 0].set_ylabel('Code Coverage (%)', fontsize=12)
axes[0, 0].legend(title='Strategy')
axes[0, 0].axhline(y=100, color='gray', linestyle='--', label='100% Coverage')

# --- Plot 2: Coverage vs. Time ---
sns.lineplot(ax=axes[0, 1], data=df, x='Avg Elapsed Time (s)', y='Coverage (%)', hue='Strategy', style='Strategy', markers=True, dashes=False, linewidth=2.5)
axes[0, 1].set_title('Coverage Growth Curve (vs. Time)', fontsize=16)
axes[0, 1].set_xlabel('Elapsed Time (s)', fontsize=12)
axes[0, 1].set_ylabel('Code Coverage (%)', fontsize=12)
axes[0, 1].get_legend().remove() # Avoid duplicate legends

# --- Plot 3: New Blocks per Step (Marginal Efficiency) ---
sns.barplot(ax=axes[1, 0], data=df_sorted, x='Step', y='New Blocks per Step Interval', hue='Strategy')
axes[1, 0].set_title('New Blocks Discovered per 1000 Steps (Burst Power)', fontsize=16)
axes[1, 0].set_xlabel('Analysis Step Interval', fontsize=12)
axes[1, 0].set_ylabel('Newly Discovered Basic Blocks', fontsize=12)
axes[1, 0].get_legend().remove()

# --- Plot 4 (REPLACED): Time to Reach Coverage Milestones ---
milestones = [25, 50, 75, 90, 95]
milestone_data = []

for strategy in df['Strategy'].unique():
    strategy_df = df[df['Strategy'] == strategy].sort_values('Step')
    for m in milestones:
        # Use numpy's interpolation function for simplicity and accuracy
        # It handles cases where milestones are outside the data range
        time_to_milestone = np.interp(m, strategy_df['Coverage (%)'], strategy_df['Avg Elapsed Time (s)'])
        
        # If the max coverage is less than the milestone, interp will extrapolate.
        # We should mark this as not reached.
        if strategy_df['Coverage (%)'].max() < m:
            time_to_milestone = np.nan # Mark as Not a Number if not reached
            
        milestone_data.append({
            'Strategy': strategy,
            'Milestone (%)': f"{m}%", # Format for better axis labels
            'Time to Reach (s)': time_to_milestone
        })

milestone_df = pd.DataFrame(milestone_data)

sns.barplot(ax=axes[1, 1], data=milestone_df, x='Milestone (%)', y='Time to Reach (s)', hue='Strategy')
axes[1, 1].set_title('Time to Reach Coverage Milestones', fontsize=16)
axes[1, 1].set_xlabel('Coverage Milestone', fontsize=12)
axes[1, 1].set_ylabel('Time (s)', fontsize=12)
axes[1, 1].get_legend().remove()


# --- Final Adjustments and Saving ---
plt.tight_layout(rect=[0, 0, 1, 0.96]) # Adjust layout to fit suptitle
plt.savefig('advanced_coverage_analysis.png', dpi=300) # Save as a high-resolution image
print("Generated advanced analysis plot: advanced_coverage_analysis.png")
plt.show()