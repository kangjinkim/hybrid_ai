import pandas as pd
import sys
from pathlib import Path

def analyze_results(csv_path):
    print(f"--- Analyzing results from {csv_path} ---")
    try:
        df = pd.read_csv(csv_path)
    except FileNotFoundError:
        print("Error: CSV file not found. Please run the experiment first.")
        return

    if df.empty:
        print("Error: CSV file is empty.")
        return

    # Filter for 'proposed' approach for detailed analysis
    proposed_df = df[df['approach'] == 'proposed']
    baseline_df = df[df['approach'] == 'baseline']

    print(f"Total Scenarios: {len(df['scenario_id'].unique())}")
    print(f"Proposed: {len(proposed_df)}, Baseline: {len(baseline_df)}")
    
    # --- Hypothesis 1: Evidence Efficiency ---
    print("\n[Hypothesis 1] Evidence Efficiency")
    print("Goal: Check if interaction count decreases with more initial evidence (Proposed) vs Baseline (Insensitive).")
    
    h1_proposed = proposed_df.groupby('num_initial_evidence')['num_questions_asked'].agg(['mean', 'std', 'count'])
    h1_baseline = baseline_df.groupby('num_initial_evidence')['num_questions_asked'].agg(['mean', 'std', 'count'])
    
    print("\nProposed System Questions by Evidence Count:")
    print(h1_proposed)
    print("\nBaseline System Questions by Evidence Count:")
    print(h1_baseline)
    
    # Verification check logic
    means_prop = h1_proposed['mean']
    # Check if trend is generally decreasing
    is_decreasing = means_prop.is_monotonic_decreasing or (means_prop.iloc[-1] < means_prop.iloc[0])
    print(f"\nTrend Check (Proposed): Decreasing? {is_decreasing}")

    # --- Hypothesis 2: Request Type Complexity ---
    print("\n[Hypothesis 2] Request Type Complexity")
    print("Goal: Check if 'time_change' requires fewer interactions than 'resource_change'.")
    
    h2_stats = proposed_df.groupby('request_type')['num_questions_asked'].agg(['mean', 'std', 'count'])
    print("\nProposed System Questions by Request Type:")
    print(h2_stats)
    
    try:
        time_mean = h2_stats.loc['time_change', 'mean']
        res_mean = h2_stats.loc['resource_change', 'mean']
        diff = res_mean - time_mean
        print(f"\nDifference (Resource - Time): {diff:.4f}")
        print(f"Hypothesis Check: Time < Resource? {time_mean < res_mean}")
    except KeyError:
        print("Warning: Missing request types in data.")

    # --- Hypothesis 3: Operator Profile Sensitivity ---
    print("\n[Hypothesis 3] Operator Profile Sensitivity")
    print("Goal: Check if different operator profiles lead to different interaction patterns.")
    
    # Filter out 'unknown' profiles if any (shouldn't be if generated correctly)
    op_df = proposed_df[proposed_df['operator_profile'] != 'unknown']
    
    if op_df.empty:
        print("Warning: No operator profile data found.")
    else:
        h3_stats = op_df.groupby('operator_profile')['num_questions_asked'].agg(['mean', 'std', 'count'])
        print("\nProposed System Questions by Operator Profile:")
        print(h3_stats)
        
        # Simple variation check
        max_mean = h3_stats['mean'].max()
        min_mean = h3_stats['mean'].min()
        print(f"\nMax Mean: {max_mean:.4f}, Min Mean: {min_mean:.4f}")
        print(f"Variation exists? {max_mean > min_mean}")

if __name__ == "__main__":
    analyze_results("experiment_results.csv")
