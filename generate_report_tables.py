import pandas as pd
import sys

def generate_tables():
    try:
        df = pd.read_csv("batch_experiment_results.csv")
    except FileNotFoundError:
        print("Error: batch_experiment_results.csv not found.")
        return

    # --- H1: Operator Profile Efficiency ---
    print("\n### Table 1: Operator Profile Efficiency (H1)")
    h1 = df.groupby("operator")[["initial_entropy_sum", "num_questions", "total_info_gain"]].mean().reset_index()
    h1.columns = ["Operator", "Avg Initial Entropy (Bits)", "Avg Questions Asked", "Avg Info Gain"]
    print(h1.to_markdown(index=False, floatfmt=".2f"))

    # --- H2: Weather Impact and Failure Analysis ---
    # We want to see not just % Feasible, but WHY it failed (Timeout vs Infeasible)
    print("\n### Table 2: Feasibility & Failure Analysis by Weather (H2)")
    
    # Calculate % Solved
    feasibility = df.groupby("weather")[["solved"]].mean().reset_index()
    feasibility["solved"] = feasibility["solved"] * 100
    
    # Check failure status distribution
    if "solver_status" in df.columns:
        status_counts = df.groupby(["weather", "solver_status"]).size().unstack(fill_value=0)
        # Calculate percentages
        status_pct = status_counts.div(status_counts.sum(axis=1), axis=0) * 100
        
        # Merge
        h2 = pd.merge(feasibility, status_pct, on="weather", how="left")
        h2.rename(columns={"solved": "Solved Rate (%)"}, inplace=True)
        print(h2.to_markdown(index=False, floatfmt=".1f"))
    else:
        print("solver_status column missing (run analyze_new_results.py first).")
        print(feasibility.to_markdown(index=False, floatfmt=".1f"))

    # --- H3: Critical Urgency Impact ---
    print("\n### Table 4: Question Count by Priority")
    h3 = df.groupby("priority")[["num_questions"]].mean().reset_index()
    h3.columns = ["Priority", "Avg Questions"]
    print(h3.to_markdown(index=False, floatfmt=".2f"))

if __name__ == "__main__":
    generate_tables()
