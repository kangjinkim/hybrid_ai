import csv
import json
import logging
import random
import sys
import time
from pathlib import Path

# Add project root to sys.path for robust imports
project_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(project_root))

from intent_recognizer.intent_scoping_r5 import (
    determine_query_variables,
    run_interactive_intent_recognition,
    transform_evidence_structure,
    load_json_file
)
from intent_recognizer.logger_config import setup_logging

logger = logging.getLogger("EXPERIMENT_RUNNER")


def generate_scenarios(num_scenarios, question_library):
    """Generates a batch of random scenarios for the experiment."""
    logger.info(f"--- Generating {num_scenarios} random scenarios ---")
    scenarios = []

    request_types = ['time_change', 'resource_change', 'general_modification']
    evidence_pool = [
        "evidence(env, vertiport_congestion, high).",
        "evidence(env, vertiport_congestion, low).",
        "evidence(history, operator_profile, operator_a).",
        "evidence(history, operator_profile, operator_b).",
        "evidence(history, operator_profile, operator_c).",
        "evidence(history, operator_profile, operator_d).",
        "evidence(history, operator_profile, operator_e).",
        "evidence(request, task_priority, emergency).",
        "evidence(request, task_priority, normal)."
    ]

    # The ground truth needs to contain answers for two types of things:
    # 1. Regular questions asked to gather evidence (e.g., 'user_stated_priority').
    # 2. Final intent variables that might be part of a forced choice (e.g., 'scope_intent').
    all_question_nodes = list(question_library.keys())
    # We need to know what the final intent variables are. We can infer this from the CPT library.
    config = load_json_file(Path(__file__).resolve().parent / "config.json")
    cpt_library = load_json_file(Path(__file__).resolve().parent / config["file_paths"]["cpt_library"])
    all_intent_nodes = {cpt['variables'][0] for cpt in cpt_library.values() if not cpt['variables'][1:]} # Nodes with no parents are intents
    all_ground_truth_nodes = set(all_question_nodes) | all_intent_nodes
    
    for i in range(num_scenarios):
        scenario_id = f"scen_{i:03d}"
        
        # 1. Generate random ground truth answers for the simulated user
        ground_truth_intents = {}
        for q_node in all_ground_truth_nodes:
            possible_answers = []
            if q_node in question_library:
                # This is a node that can be asked as a question.
                possible_answers = [
                    resp for resp in question_library[q_node]['responses'].values()
                    if resp != "i'm_not_sure"
                ]
            elif q_node in cpt_library:
                # This is an intent node (not a question). Get its states from the CPT.
                possible_answers = cpt_library[q_node]['state_names'][q_node]

            if possible_answers:
                ground_truth_intents[q_node] = random.choice(possible_answers)

        # 2. Generate random initial evidence
        num_evidence_to_sample = random.choice([0, 1, 2, 3])
        initial_evidence_facts = random.sample(evidence_pool, k=num_evidence_to_sample)

        # 3. Create the scenario object
        scenario = {
            "scenario_id": scenario_id,
            "request_type": random.choice(request_types),
            "initial_evidence_facts": initial_evidence_facts,
            "ground_truth_intents": ground_truth_intents,
            "num_initial_evidence": num_evidence_to_sample
        }
        scenarios.append(scenario)
    
    logger.info("...Scenario generation complete.")
    return scenarios


def create_answer_provider(ground_truth_intents):
    """
    Creates a simulated user (answer provider) function based on ground truth.
    This is a closure that captures the ground truth dictionary.
    """
    def answer_provider(question_info_or_dist):
        # Handle two cases: a regular question or a forced final choice
        if isinstance(question_info_or_dist, dict) and 'question_text' in question_info_or_dist:
            # It's a regular question. The node name is now passed directly.
            node_name = question_info_or_dist.get('node_name')
            
            if node_name in ground_truth_intents:
                return ground_truth_intents[node_name]
            else:
                logger.warning(f"Answer provider could not find ground truth for question node '{node_name}'")
                return "i'm_not_sure"
        
        elif isinstance(question_info_or_dist, dict): # It's a forced choice distribution
            # The intent variable name is now passed directly in the dictionary.
            intent_variable = question_info_or_dist.get("intent_variable", "")
            if intent_variable and intent_variable in ground_truth_intents:
                return ground_truth_intents[intent_variable]
            else:
                # Fallback: just pick the highest probability one.
                # First, filter out any non-numeric values (like 'intent_variable')
                # to prevent a crash when comparing probabilities.
                prob_dist = {k: v for k, v in question_info_or_dist.items() if isinstance(v, (int, float))}
                if prob_dist:
                    return max(prob_dist, key=prob_dist.get)
        
        return "i'm_not_sure" # Default fallback

    return answer_provider


def run_baseline_dialogue(scenario, asp_files_stage2):
    """Simulates the baseline system: ask one question per ambiguity."""
    start_time = time.perf_counter()

    # The baseline's logic is to just find all initial ambiguities and "ask" about them.
    # We don't need full evidence transformation, just the request type.
    ambiguous_intents, _, _ = determine_query_variables(
        request_type=scenario['request_type'],
        initial_evidence={}, # Baseline doesn't use evidence to reduce questions
        asp_files=asp_files_stage2
    )
    
    num_questions = len(ambiguous_intents)
    
    # The baseline is assumed to always be "correct" because it asks everything it needs.
    is_correct = True

    time_taken = (time.perf_counter() - start_time) * 1000 # in ms

    return {
        "num_questions_asked": num_questions,
        "time_taken_ms": time_taken,
        "is_correct": is_correct,
        "forced_choice_triggered": False, # N/A for baseline
        "first_question_ig": None # N/A for baseline
    }


def run_proposed_dialogue(scenario, answer_provider):
    """Runs the full proposed system with the IG-based dialogue."""
    start_time = time.perf_counter()

    # The proposed system needs the evidence in the right format.
    # We'll simulate the structure that `transform_evidence_structure` creates.
    initial_evidence = {"environment": {}, "history": {}, "request": {}, "system": {}}
    for fact in scenario['initial_evidence_facts']:
        # A bit of parsing, e.g., "evidence(env, vertiport_congestion, high)."
        parts = fact.replace("evidence(", "").replace(").", "").split(", ")
        source, factor, value = parts
        if source == "env": source = "environment"
        if source == "hist": source = "history"
        initial_evidence[source][factor] = value

    # This function now returns a dictionary with all our metrics
    results = run_interactive_intent_recognition(
        initial_evidence_from_context=initial_evidence,
        pre_canned_answers=answer_provider # The function is passed here
    )

    time_taken = (time.perf_counter() - start_time) * 1000 # in ms

    # Check correctness
    final_decision = results.get("decision", {})
    is_correct = True
    for intent, value in final_decision.items():
        if intent in scenario['ground_truth_intents']:
            if scenario['ground_truth_intents'][intent] != value:
                is_correct = False
                break
    
    return {
        "num_questions_asked": results.get("num_questions_asked"),
        "time_taken_ms": time_taken,
        "is_correct": is_correct,
        "forced_choice_triggered": results.get("forced_choice_triggered"),
        "first_question_ig": results.get("first_question_ig")
    }


if __name__ == "__main__":
    setup_logging(logging.INFO)
    
    NUM_SCENARIOS = 1000
    OUTPUT_CSV_FILE = "experiment_results.csv"
    
    script_dir = Path(__file__).resolve().parent
    config = load_json_file(script_dir / "config.json")
    question_library = load_json_file(script_dir / config["file_paths"]["question_library"])

    # Prepare ASP file paths
    asp_paths = config["file_paths"]["asp_programs"]
    asp_files_nodes = str(script_dir / asp_paths["nodes"])
    asp_files_stage2 = [asp_files_nodes, str(script_dir / asp_paths["stage2"])]

    # 1. Generate Scenarios
    scenarios = generate_scenarios(NUM_SCENARIOS, question_library)
    
    all_results = []

    # 2. Run Experiment Loop
    for i, scenario in enumerate(scenarios):
        logger.info(f"--- Running Scenario {i+1}/{NUM_SCENARIOS}: {scenario['scenario_id']} ---")
        
        # Create the simulated user for this scenario
        answer_provider = create_answer_provider(scenario['ground_truth_intents'])

        # Run 1: Proposed System
        logger.info("  - Running 'proposed' system...")
        result_prop = run_proposed_dialogue(scenario, answer_provider)
        result_prop['approach'] = 'proposed'
        result_prop['scenario_id'] = scenario['scenario_id']
        result_prop['request_type'] = scenario['request_type']
        result_prop['num_initial_evidence'] = scenario['num_initial_evidence']
        
        # Extract operator profile for hypothesis verification
        op_profile = "unknown"
        for fact in scenario['initial_evidence_facts']:
            if "operator_profile" in fact:
                op_profile = fact.split(", ")[2].replace(").", "")
                break
        result_prop['operator_profile'] = op_profile

        all_results.append(result_prop)

        # Run 2: Baseline System
        logger.info("  - Running 'baseline' system...")
        result_base = run_baseline_dialogue(scenario, asp_files_stage2)
        result_base['approach'] = 'baseline'
        result_base['scenario_id'] = scenario['scenario_id']
        result_base['request_type'] = scenario['request_type']
        result_base['num_initial_evidence'] = scenario['num_initial_evidence']
        result_base['operator_profile'] = op_profile # Use same profile as proposed
        all_results.append(result_base)

    # 3. Save results to CSV
    logger.info(f"--- Experiment complete. Saving results to {OUTPUT_CSV_FILE} ---")
    if not all_results:
        logger.warning("No results were generated. CSV file will be empty.")
    else:
        fieldnames = [
            'scenario_id', 'approach', 'request_type', 'num_initial_evidence', 'operator_profile',
            'num_questions_asked', 'time_taken_ms', 'is_correct',
            'forced_choice_triggered', 'first_question_ig'
        ]
        with open(OUTPUT_CSV_FILE, 'w', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for row in all_results:
                # Convert booleans to 1/0 for easier analysis
                row['is_correct'] = 1 if row['is_correct'] else 0
                row['forced_choice_triggered'] = 1 if row.get('forced_choice_triggered') else 0
                writer.writerow(row)
    
    logger.info("Done.")