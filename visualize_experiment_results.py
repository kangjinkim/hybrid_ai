import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
import numpy as np

# Set aesthetic style
sns.set(style="whitegrid")
plt.rcParams['font.family'] = 'sans-serif'

def plot_interaction_efficiency():
    """Figure 1: Interaction Efficiency by Operator Profile"""
    try:
        df = pd.read_csv('experiment_results.csv')
        # Filter for 'proposed' approach
        df = df[df['approach'] == 'proposed']
        
        plt.figure(figsize=(10, 6))
        
        # Calculate means and errors
        stats = df.groupby('operator_profile')['num_questions_asked'].agg(['mean', 'std']).reset_index()
        
        # Bar Plot
        sns.barplot(x='operator_profile', y='num_questions_asked', data=df, palette='viridis', capsize=.1)
        
        plt.title('Interaction Efficiency by Operator Profile', fontsize=16)
        plt.xlabel('Operator Profile', fontsize=14)
        plt.ylabel('Avg. Questions Asked', fontsize=14)
        plt.ylim(0, 3.5)
        
        # Add labels
        for index, row in stats.iterrows():
            plt.text(index, row['mean'] + 0.1, f"{row['mean']:.2f}", color='black', ha="center")
            
        plt.tight_layout()
        plt.savefig('fig1_interaction_profile.png', dpi=300)
        print("Generated fig1_interaction_profile.png")
        
    except Exception as e:
        print(f"Failed to plot interaction efficiency: {e}")

def plot_speed_quality_tradeoff():
    """Figure 2: Speed vs Quality Trade-off (Box Plots)"""
    try:
        df = pd.read_csv('quality_experiment_results_fixed.csv')
        df = df[(df['proposed_makespan'] != -1) & (df['baseline_makespan'] != -1)]
        
        # Melt for plotting
        # Time
        # Convert to numeric forcing errors to NaN
        df['proposed_time'] = pd.to_numeric(df['proposed_time'], errors='coerce')
        df['baseline_time'] = pd.to_numeric(df['baseline_time'], errors='coerce')
        df['proposed_makespan'] = pd.to_numeric(df['proposed_makespan'], errors='coerce')
        df['baseline_makespan'] = pd.to_numeric(df['baseline_makespan'], errors='coerce')
        
        df = df.dropna(subset=['proposed_time', 'baseline_time', 'proposed_makespan', 'baseline_makespan'])
        
        time_df = pd.melt(df, value_vars=['proposed_time', 'baseline_time'], 
                          var_name='Strategy', value_name='Time (s)')
        # Rename for readability
        time_df['Strategy'] = time_df['Strategy'].replace({
            'proposed_time': 'Proposed (Global)', 
            'baseline_time': 'Baseline (Local)'
        })
        
        # Makespan
        qual_df = pd.melt(df, value_vars=['proposed_makespan', 'baseline_makespan'], 
                          var_name='Strategy', value_name='Makespan')
        qual_df['Strategy'] = qual_df['Strategy'].replace({
            'proposed_makespan': 'Proposed (Global)', 
            'baseline_makespan': 'Baseline (Local)'
        })
        
        # Create Subplots
        fig, axes = plt.subplots(1, 2, figsize=(14, 6))
        
        # Plot 2A: Solve Time
        sns.boxplot(x='Strategy', y='Time (s)', data=time_df, ax=axes[0], palette='coolwarm')
        axes[0].set_title('Solver Execution Time', fontsize=14)
        axes[0].set_yscale('log') # Log scale for time difference
        axes[0].set_ylabel('Time (seconds) - Log Scale')
        
        # Plot 2B: Makespan
        sns.boxplot(x='Strategy', y='Makespan', data=qual_df, ax=axes[1], palette='coolwarm')
        axes[1].set_title('Schedule Makespan (Quality)', fontsize=14)
        axes[1].set_ylabel('Total Duration (Units)')
        
        plt.suptitle("Trade-off Analysis: Speed vs. Quality", fontsize=16)
        plt.tight_layout()
        plt.savefig('fig2_speed_quality_tradeoff.png', dpi=300)
        print("Generated fig2_speed_quality_tradeoff.png")
        
    except Exception as e:
        print(f"Failed to plot tradeoff: {e}")

def plot_makespan_scatter():
    """Figure 3: Scatter Plot of Proposed vs Baseline Makespan"""
    try:
        df = pd.read_csv('quality_experiment_results_fixed.csv')
        df = df[(df['proposed_makespan'] != -1) & (df['baseline_makespan'] != -1)]
        
        plt.figure(figsize=(8, 8))
        
        sns.scatterplot(x='baseline_makespan', y='proposed_makespan', data=df, 
                        hue='req_type', style='req_type', s=100, alpha=0.7)
        
        # x=y line
        max_val = max(df['baseline_makespan'].max(), df['proposed_makespan'].max())
        plt.plot([0, max_val], [0, max_val], 'r--', label='Equal Quality (y=x)')
        
        plt.title('Makespan Comparison: Proposed vs Baseline', fontsize=16)
        plt.xlabel('Baseline Makespan (Local Repair)', fontsize=14)
        plt.ylabel('Proposed Makespan (Global Opt)', fontsize=14)
        plt.legend()
        
        plt.tight_layout()
        plt.savefig('fig3_makespan_scatter.png', dpi=300)
        print("Generated fig3_makespan_scatter.png")
        
    except Exception as e:
        print(f"Failed to plot scatter: {e}")

if __name__ == "__main__":
    plot_interaction_efficiency()
    plot_speed_quality_tradeoff()
    plot_makespan_scatter()
