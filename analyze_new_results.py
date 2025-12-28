import sys
import json
import pandas as pd
from pathlib import Path
import numpy as np

def calculate_initial_entropy(distribution):
    """Calculates entropy of the initial distribution."""
    # distribution is {val: prob}
    entropy = 0
    for prob in distribution.values():
        if prob > 0:
            entropy -= prob * np.log2(prob)
    return entropy

def analyze_results():
    print("Beginning analysis of experiment results...")
    
    # 1. Load config
    if not Path("gencfg.json").exists():
        print("Error: gencfg.json not found.")
        return

    with open("gencfg.json") as f:
        config = json.load(f)

    inst_id = config.get("inst_id")
    inst_dir = Path(config.get("inst_dir", "instances")) / inst_id
    
    print(f"Analyzing Instance Set: {inst_id} in {inst_dir}")
    
    # 2. Check for Master Result File (Solver Output)
    # The solver writes ONE big json file for the set: {inst_id_dir}_resche_milp_inst.json
    # Effectively: instances/{inst_id}/{inst_id}_resche_milp_inst.json
    res_file = inst_dir / f"{inst_id}_resche_milp_inst.json"
    
    solver_results = {}
    if res_file.exists():
        with open(res_file) as f:
            solver_data = json.load(f)
        solver_results = solver_data.get("igs", {})
    else:
        print(f"Warning: Solver result JSON not found ({res_file}). Solver metrics might be missing.")

    # 3. Aggregate Data
    records = []
    
    # Iterate through instances defined in config or found in dir
    # Using config 'igs' is safer
    instances = config.get("igs", {})
    
    for inst_prefix, ig_info in instances.items():
        ig_id = ig_info['ig_id']
        full_inst_name = f"{inst_prefix}_{ig_id}"
        base_path = inst_dir / full_inst_name
        
        # Load Request Data
        reqs_file = base_path.with_name(f"{full_inst_name}_reqs.json")
        if not reqs_file.exists():
            continue
        with open(reqs_file) as f:
            reqs_data = json.load(f)
            
        # Load Evidence Data (Scenario info)
        ev_file = base_path.with_name(f"{full_inst_name}_evidence.json")
        ev_data = {}
        if ev_file.exists():
            with open(ev_file) as f:
                ev_data = json.load(f)
                
        # Load Intent Full Data (Metrics)
        intent_file = base_path.with_name(f"{full_inst_name}_intent_full.json")
        intent_data = {}
        if intent_file.exists():
            with open(intent_file) as f:
                intent_data = json.load(f)
                
        # Process each request
        for req_id in reqs_data.get("reqs", {}):
            rec = {
                "instance_id": full_inst_name,
                "request_id": req_id,
            }
            
            # --- Scenario / Evidence ---
            if req_id in ev_data:
                # Deterministic scenario data
                context = ev_data[req_id].get("initial_evidence", {}).get("context", {})
                profile = ev_data[req_id].get("initial_evidence", {}).get("user_profile", {})
                rec["weather"] = context.get("weather_conditions", "N/A")
                rec["congestion"] = context.get("vertiport_congestion", "N/A")
                rec["priority"] = context.get("task_priority", "N/A")
                rec["magnitude"] = context.get("change_magnitude", "N/A")
                rec["operator"] = profile.get("operator_profile", "N/A")
            
            # --- Intent Metrics ---
            if req_id in intent_data:
                idata = intent_data[req_id]
                rec["num_questions"] = idata.get("num_questions_asked", 0)
                rec["forced_choice"] = idata.get("forced_choice_triggered", False)
                rec["first_question_ig"] = idata.get("first_question_ig", 0)
                
                # History analysis for entropy
                history = idata.get("history", [])
                if history:
                    # Initial state (Iteration 1)
                    first_iter = history[0]
                    # Calculate initial entropy for scope_intent and precedence_intent
                    dists = first_iter.get("distributions_at_start", {})
                    
                    e_scope = calculate_initial_entropy(dists.get("scope_intent", {}))
                    e_prec = calculate_initial_entropy(dists.get("precedence_intent", {}))
                    rec["initial_entropy_scope"] = e_scope
                    rec["initial_entropy_prec"] = e_prec
                    rec["initial_entropy_sum"] = e_scope + e_prec
                    
                    # Information Gain Sum
                    # ig_sum = sum(max(iter['information_gain_values'].values()) for iter in history)
                    # We can sum the IG of the questions asked
                    total_ig = 0
                    for entry in history:
                        igs = entry.get("information_gain_values", {})
                        if igs:
                            total_ig += max(igs.values()) # Assuming we picked the max
                    rec["total_info_gain"] = total_ig
            
            # --- Solver Results ---
            # Lookup in solver_results
            if full_inst_name in solver_results and req_id in solver_results[full_inst_name]:
                res_0 = solver_results[full_inst_name][req_id].get("0") or solver_results[full_inst_name][req_id].get(0)
                if res_0:
                    rec["solver_makespan"] = res_0.get("total_dur", -1)
                    rec["solver_time"] = res_0.get("time", -1)
                    rec["solver_status"] = res_0.get("status", "Optimal" if rec["solver_makespan"] != -1 else "Unknown Failure")
                    rec["solved"] = (rec["solver_makespan"] != -1)
                else:
                    rec["solver_makespan"] = -1
                    rec["solver_time"] = -1
                    rec["solver_status"] = "No Result"
                    rec["solved"] = False
            else:
                # Fallback: Check for individual .lp file
                # Naming: {inst_prefix}_{ig_id}_sol_resch_milp_{req_id}_00.lp
                sol_lp = base_path.parent / f"{base_path.name}_sol_resch_milp_{req_id}_00.lp"
                if sol_lp.exists():
                    with open(sol_lp) as f:
                        content = f.read()
                    import re
                    m = re.search(r'total_dur\((\d+)\)', content)
                    if m:
                        rec["solver_makespan"] = int(m.group(1))
                        rec["solver_time"] = -1 # Unknown
                        rec["solver_status"] = "Optimal (Recovered)"
                        rec["solved"] = True
                    else:
                        rec["solver_makespan"] = -1
                        rec["solver_time"] = -1
                        rec["solver_status"] = "Parse Error"
                        rec["solved"] = False # Changed to False if duration not found
                else:
                    rec["solver_makespan"] = -1
                    rec["solver_time"] = -1
                    rec["solver_status"] = "Not Run / Crashed"
                    rec["solved"] = False
                
            records.append(rec)
            
    # 4. Save to CSV
    if not records:
        print("No records found to analyze.")
        return
        
    df = pd.DataFrame(records)
    output_file = "batch_experiment_results.csv"
    df.to_csv(output_file, index=False)
    print(f"\nAnalysis Complete. Saved {len(df)} records to {output_file}.")
    print("\nSummary Stats:")
    print(df.describe())

if __name__ == "__main__":
    analyze_results()
