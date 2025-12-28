import os
import sys
import json
import random
import subprocess
import shutil
from pathlib import Path

# Add project root to path
sys.path.append(str(Path(__file__).resolve().parent))
sys.path.append(str(Path(__file__).resolve().parent / "generation"))

from generation.generate_instance import run_instance_generation
from generation.default_instance import bootstrap_if_needed
from generation.generate_requests import generate_requests
from generation.generate_evidence import generate_evidence_for_requests
from generation.generate_intents import generate_intents

def run_experiment(num_instances=5):
    """
    Orchestrates the Bayesian Network Experiment.
    1. Generates instances.
    2. Generates requests.
    3. Assigns scenarios to requests using a Factorial Design.
    4. Generates evidence, intents.
    5. Runs the MILP solver.
    """
    print("==================================================")
    print("   Running Bayesian Network Experiment")
    print("==================================================")

    # 1. Load Scenarios
    with open("scenarios.json", "r") as f:
        scenarios = json.load(f)
    print(f"Loaded {len(scenarios)} scenarios.")

    # 2. Configure and Generate Instances
    inst_count = num_instances
    reqs_per_instance = 3 
    
    # Create temporary config for generation
    # We write to gencfg.json directly so run_instance_generation picks it up in Bootstrap mode
    gencfg = {
        "duration_max": 5,
        "task_max_count": 20,
        "resource_type_count": 4, # 0,1,2,3
        "resource_quarter": 2,
        "amount_quarter": 5,
        "low_bound": 2,
        "high_bound": 5,
        "inst_count_max": 1,
        "igs": {},
        "ids": [],
        "num_of_insts": inst_count,
        "inst_id": "WILL_BE_OVERWRITTEN", 
        "inst_dir": "instances", # Hardcoded constraint in generate_instance.py
        "timeout": 60, 
    }
    
    with open("gencfg.json", "w") as f:
        json.dump(gencfg, f, indent=4)
        
    print(f"\n[Step 1] Generating and Solving {inst_count} instances (Bootstrap)...")
    # bootstrap_if_needed detects missing solutions and runs generation + solving
    bootstrap_if_needed()
    
    # Reload config to get the generated Instance Set ID
    with open("gencfg.json") as f:
        gencfg = json.load(f)

    # Correct pathing based on generate_instance behavior
    inst_dir = Path(gencfg['inst_dir']) / gencfg['inst_id']
    
    # 3. Loop through instances and run pipeline
    scenario_idx = 0
    total_scenarios = len(scenarios)
    
    instance_prefixes = list(gencfg['igs'].keys())
    print(f"Processing {len(instance_prefixes)} instances from config.")

    for inst_prefix in instance_prefixes:
        ig_id = gencfg['igs'][inst_prefix]['ig_id']
        prefix_name = f"{inst_prefix}_{ig_id}"
        base_path = inst_dir / prefix_name
        
        print(f"\n--- Processing Instance: {prefix_name} ---")
        
        # A. Generate Requests
        # We generate 3 requests per instance
        reqs_data = generate_requests(base_path, num_requests=reqs_per_instance)
        
        # Save Requests
        reqs_file = base_path.with_name(f"{base_path.name}_reqs.json")
        with open(reqs_file, 'w') as f:
            json.dump(reqs_data, f, indent=4)
            
        # B. Assign Scenarios and Generate Evidence
        scenario_map = {}
        for req_id in reqs_data['reqs']:
            # Assign scenario in round-robin fashion
            scenario = scenarios[scenario_idx % total_scenarios]
            scenario_map[req_id] = scenario
            scenario_idx += 1
            
        evidence_data = generate_evidence_for_requests(base_path, reqs_data, scenario_map)
        
        # Save Evidence
        evidence_file = base_path.with_name(f"{base_path.name}_evidence.json")
        with open(evidence_file, 'w') as f:
            json.dump(evidence_data, f, indent=4)
            
        # C. Generate Intents
        intent_data, full_data = generate_intents(base_path, reqs_data, evidence_data)
        
        # Save Intents
        intent_file = base_path.with_name(f"{base_path.name}_intent.json")
        with open(intent_file, 'w') as f:
            json.dump(intent_data, f, indent=4)
            
        full_intent_file = base_path.with_name(f"{base_path.name}_intent_full.json")
        with open(full_intent_file, 'w') as f:
            json.dump(full_data, f, indent=4)
            
    # End of generation loop
    
    print("\n[Step 2] Running MILP Solver for all instances...")
    # gencfg.json is already in place
    
    # Run solver
    try:
        subprocess.run([sys.executable, "solve_reschedule_milp.py"], check=True)
        print("Solver completed.")
    except subprocess.CalledProcessError as e:
        print(f"Solver failed: {e}")
        
    print("\n[Step 3] Experiment Pipeline Completed.")
    print("Results should be in the instance folders (sol_resch_milp).")
    print("Run `analyze_new_results.py` (to be created) to aggregate metrics.")

if __name__ == "__main__":
    # Conduct full experiment with 500 instances
    run_experiment(num_instances=500)
