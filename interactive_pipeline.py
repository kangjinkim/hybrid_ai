import json
import logging
from typing import Dict, Any
import argparse
import os
import random
import sys
from pathlib import Path
import subprocess

# Add the project's root directory to sys.path. This allows for absolute imports
# from any script in the project, making the import system more robust.
project_root = Path(__file__).resolve().parents[1] # .../rcpsp/intent_driven/
sys.path.insert(0, str(project_root))

from intent_recognizer.intent_scoping_r5 import run_interactive_intent_recognition
from intent_recognizer.logger_config import setup_logging
from intent_recognizer.plot_schedule import plot_schedule_comparison
from intent_recognizer.solver.asp_form import (
    load_file, parse_inst_predicates, parse_initial_solution
)
from intent_recognizer.request import Request
from intent_recognizer.determine_request_type import determine_req_type

logger = logging.getLogger("INTERACTIVE_PIPELINE")

def select_from_dict(options: Dict[str, Any], prompt: str) -> str:
    """Generic helper to prompt user to select a key from a dictionary."""
    print(f"\n{prompt}")
    for key in options.keys():
        print(f"  - {key}")
    
    while True:
        choice = input("Enter your choice: ")
        if choice in options:
            return choice
        print(f"Invalid choice. Please select one of the available options.")

def show_initial_schedule(base_path_prefix: Path, request: Request):
    """
    Loads the initial schedule and visualizes the Gantt and resource charts.
    """
    logger.info("--- Visualizing Initial Schedule State ---")
    inst_file = base_path_prefix.with_name(f"{base_path_prefix.name}_inst.lp")
    init_sol_file = base_path_prefix.with_name(f"{base_path_prefix.name}_sol_asp.lp")

    if not inst_file.exists() or not init_sol_file.exists():
        logger.warning("Could not find instance or solution file for visualization. Skipping.")
        return

    try:
        # 1. Parse instance and solution files
        preds = parse_inst_predicates(load_file(inst_file))
        sol_preds = parse_initial_solution(load_file(init_sol_file))

        # 2. Prepare schedule data structure for the plot function
        initial_schedule = {
            'name': 'Initial Schedule',
            'starts': {s.tid: s.tstep for s in sol_preds.get('start', [])},
            'durs': preds.get('durs', {}),
            'rsreqs': preds.get('rsreqs', {}),
            'psrels': preds.get('psrels', [])
        }

        # 3. Call the visualizer
        plot_schedule_comparison(
            schedules=[initial_schedule],
            preds=preds,
            request=request,
            title=f"Initial State for {base_path_prefix.name}\n(Highlighting Task for Request)",
            output_file=None  # Show plot interactively
        )
    except Exception as e:
        logger.error(f"An error occurred during visualization: {e}")

def show_request_details(request_id: str, request_list: list):
    """Prints a formatted summary of the request."""
    logger.info("--- Analyzing Selected Request ---")
    details = [f"  - Request ID: {request_id}"]
    if len(request_list) == 2: # Time change
        details.append(f"  - Type: Time Change")
        details.append(f"  - Target Task: {request_list[0]}")
        details.append(f"  - Desired Timestep: {request_list[1]}")
    elif len(request_list) == 4: # Resource change
        details.append(f"  - Type: Resource Change")
        details.append(f"  - Target Task: {request_list[0]}")
        details.append(f"  - Desired Timestep: {request_list[1]}")
        details.append(f"  - Target Resource: {request_list[2]}")
        details.append(f"  - Target Amount: {request_list[3]}")
    
    logger.info('\n'.join(details))

def translate_decision_to_spec(decision: Dict[str, str]) -> list:
    """
    Translates the BN decision dict to the boolean list spec for the solver.
    This is a helper function adapted from generate_intents.py.

    Mapping:
    - spec[0]: optimal (True) vs. respect (False) -> scope_intent
    - spec[1]: dependent (True) vs. independent (False) -> precedence_intent

    Args:
        decision (dict): The final decision from the BN.

    Returns:
        list: A list of booleans, e.g., [False, True].
    """
    is_optimal = (decision.get('scope_intent') == 'global_optimization')
    is_dependent = (decision.get('precedence_intent') == 'keep_precedence')

    return [is_optimal, is_dependent]


def main():
    """
    Main function to orchestrate the interactive intent recognition pipeline.
    """
    parser = argparse.ArgumentParser(description="Run the interactive intent recognition pipeline.")
    parser.add_argument(
        "--random",
        action="store_true",
        help="Select a random instance and request instead of prompting the user."
    )
    args = parser.parse_args()

    setup_logging(logging.INFO)
    script_dir = Path(__file__).resolve().parent

    # Load gencfg to find instances
    try:
        with open(script_dir / "gencfg.json") as f:
            gencfg = json.load(f)
    except FileNotFoundError:
        logger.critical("Error: gencfg.json not found. Please run the 'generate' stage first.")
        sys.exit(1)

    inst_id_dir = script_dir / gencfg['inst_dir'] / gencfg['inst_id']

    while True: # Main loop to allow multiple simulations
        logger.info("--- Starting New Interactive Intent Recognition Simulation ---")

        # 1. Select an instance and request (either randomly or via prompt)
        if args.random:
            logger.info("--- Randomly selecting instance and request ---")
            instance_id = random.choice(list(gencfg['igs'].keys()))
            logger.info(f"Selected instance: {instance_id}")
        else:
            instance_id = select_from_dict(gencfg['igs'], "Please select an instance to simulate:")

        ig_id = gencfg['igs'][instance_id]['ig_id']
        base_path_prefix = inst_id_dir / f"{instance_id}_{ig_id}"

        # --- At this point, `base_path_prefix` is set ---
        inst_file_for_parsing = base_path_prefix.with_name(f"{base_path_prefix.name}_inst.lp")
        preds_for_parsing = parse_inst_predicates(load_file(inst_file_for_parsing))

        # 2. Load corresponding request and evidence files
        reqs_file = base_path_prefix.with_name(f"{base_path_prefix.name}_reqs.json")
        evidence_file = base_path_prefix.with_name(f"{base_path_prefix.name}_evidence.json")
        intent_file = base_path_prefix.with_name(f"{base_path_prefix.name}_intent.json")

        try:
            requests_data = json.load(reqs_file.open())
            evidence_data = json.load(evidence_file.open())
            # Load the pre-generated intents to get the "ground truth"
            ground_truth_intents = json.load(intent_file.open())
        except FileNotFoundError as e:
            logger.error(f"Error: Missing input file for instance '{instance_id}': {e.filename}")
            logger.error("Please ensure 'generate' stage has been run for this instance.")
            logger.error("Skipping to next selection.")
            continue

        if args.random:
            request_id = random.choice(list(requests_data['reqs'].keys()))
            logger.info(f"Selected request: {request_id}")
        else:
            request_id = select_from_dict(requests_data['reqs'], f"Please select a request for instance '{instance_id}':")
        
        # Extract the pre-generated "ground truth" intent for this request
        ground_truth_intent_spec = ground_truth_intents.get(request_id)
        if ground_truth_intent_spec:
            logger.info(f"--- Found pre-generated ('ground truth') intent: {ground_truth_intent_spec} ---")
        else:
            logger.warning(f"Could not find a pre-generated intent for request '{request_id}'.")

        # 3. Show details of the selected request
        selected_request_list = requests_data['reqs'][request_id]
        show_request_details(request_id, selected_request_list)

        # 4. Show the initial schedule visually
        # Create a temporary request object for the visualizer to highlight the task
        rtype = determine_req_type(selected_request_list, preds_for_parsing)
        temp_request_obj = Request(rtype)
        temp_request_obj.load_from_req_list(selected_request_list)
        show_initial_schedule(base_path_prefix, temp_request_obj)

        # 5. Extract the specific evidence for the selected request
        selected_evidence = evidence_data.get(request_id)
        if not selected_evidence:
            logger.error(f"Could not find evidence for request '{request_id}' in {evidence_file.name}. Aborting.")
            continue

        # 6. Call the refactored function from intent_scoping_r5 to get the intent.
        #    This will trigger the interactive prompts for the user.
        #    (Note: pre_canned_answers are not used in interactive mode, but are for generation)
        final_intent, bn_history = run_interactive_intent_recognition(
            initial_evidence_from_context=selected_evidence['initial_evidence'],
            pre_canned_answers=selected_evidence['answers']
        )

        if not final_intent or "error" in final_intent:
            logger.error("Failed to determine a final intent for this simulation.")
        else:
            # --- Simulation of Downstream Processing ---
            output_dir = script_dir / "output"
            output_dir.mkdir(exist_ok=True)
            #intent_output_file = output_dir / f"{instance_id}_{request_id}_intent_output.json"
            #reschedule_result_file = output_dir / f"{instance_id}_{request_id}_reschedule_result.json"

            # A. Write the recognized intent to an output file.
            # This file contains the full history of the interactive session for analysis.
            intent_output_file = output_dir / f"{instance_id}_{request_id}_intent_output.json"
            logger.info(f"--- Writing final intent to {intent_output_file.name} ---")
            output_data = {
                "instance_id": instance_id,
                "request_id": request_id,
                "request_details": selected_request_list,
                "request_type": rtype,
                "ground_truth_intent": ground_truth_intent_spec,
                "recognized_intent": final_intent,
                "bn_computation_history": bn_history
            }
            with open(intent_output_file, 'w') as f:
                json.dump(output_data, f, indent=4)
            logger.info("...Write complete.")

            # # B. Read the output file back to simulate the next step (rescheduling).
            # logger.info(f"--- Reading intent from {intent_output_file.name} for rescheduling ---")
            # with open(intent_output_file, 'r') as f:
            #     intent_to_reschedule = json.load(f)
            # logger.info(f"Read intent: {intent_to_reschedule}")

            # # C. Perform the "rescheduling" (placeholder) and write the result to a file.
            # logger.info(f"--- Writing rescheduling result to {reschedule_result_file.name} ---")
            # reschedule_result = {
            #     "status": "rescheduled_successfully",
            #     "request_id": request_id,
            #     "request_details": selected_request_list,
            #     "intent_processed": intent_to_reschedule.get("recognized_intent", {})
            # }
            # with open(reschedule_result_file, 'w') as f:
            #     json.dump(reschedule_result, f, indent=4)
            # logger.info("...Write complete.")
            
            # B. Translate the recognized intent into the solver's expected format.
            # The solver expects a list of specs. We have one recognized intent.
            # We will create a temporary intent file for the solver to use.
            recognized_intent_spec = translate_decision_to_spec(final_intent)
            temp_intent_data = {request_id: [recognized_intent_spec]}

            # Create a temporary file path that the solver can read.
            # We'll place it in the output directory.
            temp_intent_file = output_dir / f"{instance_id}_{request_id}_temp_intent.json"
            with open(temp_intent_file, 'w') as f:
                json.dump(temp_intent_data, f, indent=4)

            # C. Invoke the rescheduling solver as a subprocess.
            logger.info("\n--- Invoking Rescheduling Solver ---")
            solver_script_path = script_dir / "solve_reschedule_milp.py"
            
            original_intent_file = base_path_prefix.with_name(f"{base_path_prefix.name}_intent.json")
            backup_intent_file = original_intent_file.with_suffix(".json.bak")

            try:
                # Backup original intent file and replace with our temp one
                if original_intent_file.exists():
                    original_intent_file.rename(backup_intent_file)
                temp_intent_file.rename(original_intent_file)

                # Prepare arguments for the solver script
                solve_args = [
                    "--instance", instance_id,
                    "--request", request_id,
                    "--intent_idx", "0"  # Our temp file has only one intent at index 0
                ]
                
                logger.info(f"Running solver with args: {solve_args}")
                subprocess.run(
                    [sys.executable, str(solver_script_path)] + solve_args,
                    cwd=script_dir,
                    check=True, # This will raise an error if the solver fails
                )
                logger.info("--- Solver finished successfully ---")

            except subprocess.CalledProcessError as e:
                logger.error(f"!!! Rescheduling solver failed with return code {e.returncode} !!!")
            finally:
                # Restore the original intent file
                original_intent_file.rename(temp_intent_file) # Rename temp back
                if backup_intent_file.exists():
                    backup_intent_file.rename(original_intent_file)

            logger.info("\n✅✅✅ Interactive simulation finished successfully! ✅✅✅")

        # Ask user if they want to run another simulation
        if args.random: # If in random mode, exit after one loop
            break
        run_again = input("\nRun another simulation? (y/n): ").lower()
        if run_again != 'y':
            break

    logger.info("--- Exiting Interactive Pipeline ---")

if __name__ == "__main__":
    main()