import json
import os
import sys
import random
from pathlib import Path

# Add project root path
root_path = Path(__file__).resolve().parent.parent
sys.path.append(str(root_path))

from solver.asp_form import (load_file, parse_initial_solution)


def get_total_duration(base_path_prefix):
    """Helper to parse the total duration from the solution file."""
    init_sol_file = Path(base_path_prefix).with_name(
        f"{Path(base_path_prefix).name}_sol_asp.lp"
    )
    if not init_sol_file.exists():
        return 100  # Fallback duration
    _init_sol = load_file(init_sol_file)
    _preds_sol = parse_initial_solution(_init_sol)
    return _preds_sol["total_dur"]


def generate_evidence_for_requests(base_path_prefix, reqs_data, scenario_config_map=None):
    """
    Generates contextual and answer evidence for a set of requests.

    Args:
        base_path_prefix (str or Path): The base path and prefix for the
            instance files, used to get schedule metadata.
        reqs_data (dict): The requests data loaded from a _reqs.json file.
        scenario_config_map (dict, optional): A map of {req_id: scenario_config} to force deterministic evidence.

    Returns:
        dict: A dictionary of generated evidence, keyed by request ID.
    """
    all_evidence = {}
    total_duration = get_total_duration(base_path_prefix)

    # Define the possible states for each evidence factor
    # These are the factors that are not directly derived from the request
    CONTEXT_FACTORS = {
        "vertiport_congestion": ["low", "high", "critical"],
        "task_priority": ["emergency", "vip_passenger", "standard_cargo"],
        "operator_profile": ["operator_a", "operator_b", "operator_c", "operator_d", "operator_e"],
        "weather_conditions": ["clear", "rain", "storm"],
        "aircraft_status": ["optimal", "maintenance_due", "critical_fault"],
    }

    ANSWER_FACTORS = {
        "user_stated_priority": ["stability", "task_completion"],
        "accepts_collateral_delay": ["yes", "no"],
        "user_stated_precedence_policy": ["maintain_sequence", "find_best_time"],
        "resource_impact": ["local_only", "system_wide"],
    }

    for req_id, req_list in reqs_data["reqs"].items():
        label = reqs_data["labels"][req_id]

        # --- 1. Generate Initial Context Evidence ---
        initial_evidence = {
            "context": {},
            "user_profile": {},
            "system": {}
        }

        scenario_config = None
        if scenario_config_map and req_id in scenario_config_map:
            scenario_config = scenario_config_map[req_id]

        if scenario_config:
            # Deterministic Generation
            scenario = scenario_config # Expecting dict like {"operator":..., "weather":..., "status":...}
            
            # 1. Direct Assignment
            initial_evidence["user_profile"]["operator_profile"] = scenario["operator"]
            initial_evidence["context"]["weather_conditions"] = scenario["weather"]
            initial_evidence["context"]["aircraft_status"] = scenario["status"]
            
            # 2. Causal Consistency
            # Weather -> Congestion
            if scenario["weather"] == "storm":
                initial_evidence["context"]["vertiport_congestion"] = "critical"
            elif scenario["weather"] == "rain":
                initial_evidence["context"]["vertiport_congestion"] = "high"
            else:
                initial_evidence["context"]["vertiport_congestion"] = "low"
            
            # Status -> Priority -> Urgency
            if scenario["status"] == "critical_fault":
                initial_evidence["context"]["task_priority"] = "emergency"
            else:
                 initial_evidence["context"]["task_priority"] = random.choice(CONTEXT_FACTORS["task_priority"])
            
        else:
            # Random Generation (Existing Logic)
            for factor, states in CONTEXT_FACTORS.items():
                if factor == "operator_profile":
                    initial_evidence["user_profile"][factor] = random.choice(states)
                else:
                    initial_evidence["context"][factor] = random.choice(states)

        # Derive context from the request itself
        if label == "time_change":
            initial_evidence["system"]["is_time_related"] = "yes"
            initial_evidence["system"]["is_resource_related"] = "no"
            # change_magnitude for time change
            delay = req_list[1]  # Assuming new start time is the second element
            if delay < total_duration * 0.1:
                magnitude = "minor"
            elif delay < total_duration * 0.3:
                magnitude = "moderate"
            else:
                magnitude = "major"
            initial_evidence["context"]["change_magnitude"] = magnitude

        elif label == "resource_change":
            initial_evidence["system"]["is_time_related"] = "no"
            initial_evidence["system"]["is_resource_related"] = "yes"
            # change_magnitude for resource change can be simplified
            initial_evidence["context"]["change_magnitude"] = random.choice(
                ["minor", "moderate", "major"])

        # --- 2. Generate Pre-canned Answers ---
        answers = {}
        for factor, states in ANSWER_FACTORS.items():
            answers[factor] = random.choice(states)

        all_evidence[req_id] = {
            "initial_evidence": initial_evidence,
            "answers": answers,
            # Store scenario ID if available for tracking
            "scenario_id": scenario_config.get("id") if scenario_config else "random"
        }

    return all_evidence


def run_evidence_generation():
    """Main execution function for generating evidence."""
    try:
        with open("gencfg.json") as f:
            gencfg = json.load(f)
    except FileNotFoundError:
        print("Error: gencfg.json not found. This should not happen if pipeline is run correctly.")
        sys.exit(1)

    inst_id_dir = Path(gencfg['inst_dir']) / gencfg['inst_id']

    # Loop through all instances defined in the config file
    for inst_prefix, ig_info in gencfg['igs'].items():
        ig_id = ig_info['ig_id']
        base_path_prefix = inst_id_dir / f"{inst_prefix}_{ig_id}"

        reqs_file = base_path_prefix.with_name(f"{base_path_prefix.name}_reqs.json")
        try:
            with open(reqs_file) as f:
                requests_data = json.load(f)
        except FileNotFoundError:
            print(f"Error: Requests file not found at {reqs_file}")
            print("Please run generate_requests.py first for this instance.")
            continue # Skip to the next instance

        print(f"--- Generating evidence for requests in: {reqs_file.name} ---")
        evidence_data = generate_evidence_for_requests(base_path_prefix, requests_data)

        if evidence_data:
            output_file = base_path_prefix.with_name(f"{base_path_prefix.name}_evidence.json")
            with open(output_file, 'w') as f:
                json.dump(evidence_data, f, indent=4)
            print(f"  Successfully generated evidence for {len(evidence_data)} requests.")
            print(f"  Saved to: {output_file}\n")


if __name__ == '__main__':
    run_evidence_generation()
