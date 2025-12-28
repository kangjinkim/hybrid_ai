import pandas as pd
import sys
import os

def analyze_quality(results_file="quality_experiment_results.csv"):
    if not os.path.exists(results_file):
        print(f"File {results_file} not found.")
        return

    df = pd.read_csv(results_file)
    
    # Filter out failed runs (-1 makespan)
    df = df[(df['proposed_makespan'] != -1) & (df['baseline_makespan'] != -1)]
    
    print(f"Analyzed {len(df)} valid requests.")
    
    # 1. Overall Comparisons
    mean_prop_make = df['proposed_makespan'].mean()
    mean_base_make = df['baseline_makespan'].mean()
    
    mean_prop_time = df['proposed_time'].mean()
    mean_base_time = df['baseline_time'].mean()
    
    print("\n--- Overall Performance ---")
    print(f"Mean Makespan: Proposed={mean_prop_make:.2f} vs Baseline={mean_base_make:.2f}")
    print(f"Mean Solve Time: Proposed={mean_prop_time:.4f}s vs Baseline={mean_base_time:.4f}s")
    
    # 2. Win/Loss/Tie Rate
    # Win = Proposed < Baseline (Better quality)
    wins = df[df['proposed_makespan'] < df['baseline_makespan']]
    ties = df[df['proposed_makespan'] == df['baseline_makespan']]
    losses = df[df['proposed_makespan'] > df['baseline_makespan']]
    
    n = len(df)
    print("\n--- Proposed Strategy vs Baseline ---")
    print(f"Wins (Lower Makespan): {len(wins)} ({len(wins)/n*100:.1f}%)")
    print(f"Ties (Equal):         {len(ties)} ({len(ties)/n*100:.1f}%)")
    print(f"Losses (Worse):       {len(losses)} ({len(losses)/n*100:.1f}%)")
    
    # 3. By Request Type
    print("\n--- Breakdown by Request Type ---")
    for rtype in df['req_type'].unique():
        sub = df[df['req_type'] == rtype]
        m_prop = sub['proposed_makespan'].mean()
        m_base = sub['baseline_makespan'].mean()
        print(f"{rtype}: Prop={m_prop:.2f}, Base={m_base:.2f} (Delta: {m_base - m_prop:.2f})")
        
    # 4. Cost-Benefit Analysis (Simplified)
    # Assume 1 Question cost = 5% of Makespan? No, standard metrics.
    # Just output the raw trade-off: 
    # Delta Time (Cost) = Prop_Time - Base_Time (This is solver time, not interaction time)
    # Interaction Time (from Exp 1) is ~2 q * User_Delay.
    
    # We will verify "Hypothesis A": Proposed Makespan < Baseline Makespan.
    if mean_prop_make < mean_base_make:
        print("\n[VERIFIED] Hypothesis A: Proposed strategy yields lower average makespan.")
    else:
        print("\n[REJECTED] Hypothesis A: Proposed strategy does NOT yield lower average makespan.")

if __name__ == "__main__":
    analyze_quality()
