import json
import os
import sys
from pathlib import Path
import logging
 
# Add project root to sys.path to allow absolute imports.
# The script is in .../intent_recognizer/generation, so we add the parent of `intent_recognizer`.
project_root = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(project_root))

# Imports are now absolute from the project root, which is set up by run_pipeline.py.
# This assumes intent_scoping_r5, iterative_r9, etc., are in the 'intent_recognizer' package.
from intent_recognizer.intent_scoping_r5 import determine_query_variables, load_json_file
from intent_recognizer.iterative_r9 import run_iterative_disambiguation
from intent_recognizer.generation.logger_config import setup_logging

logger = logging.getLogger(__name__)


def create_answer_provider(answers_dict, question_library):
    """
    Creates a non-interactive answer provider function.

    This function is passed to the disambiguation engine to automatically
    provide answers to questions based on the pre-generated evidence.

    Args:
        answers_dict (dict): Pre-canned answers for the current request.
        question_library (dict): The full question library.

    Returns:
        A callable provider function.
    """
    # Create a reverse mapping from question text to node name for efficiency
    text_to_node_map = {
        info['question_text']: name for name, info in question_library.items()
    }

    def provider(arg):
        # Case 1: Called from prompt_user with a question_info dict
        if isinstance(arg, dict) and 'question_text' in arg:
            question_info = arg
            node_name = text_to_node_map.get(question_info['question_text'])

            if node_name and node_name in answers_dict:
                return answers_dict[node_name]

            logger.warning(f"No pre-canned answer for '{node_name}'. "
                           "Picking first valid option as fallback.")
            return next(iter(question_info['responses'].values()))

        # Case 2: Called from present_choice_to_user with a distribution dict
        elif isinstance(arg, dict):
            distribution = arg
            # When confidence is low, just pick the most probable state
            # Convert to standard types to avoid numpy UFuncNoLoopError
            clean_dist = {str(k): float(v) for k, v in distribution.items() if k != 'intent_variable'}
            return max(clean_dist, key=clean_dist.get)

        # Should not be reached
        return "i'm_not_sure"

    return provider


def translate_decision_to_spec(decision):
    """
    Translates the BN decision dict to the boolean list for the solver.

    Mapping:
    - spec[0]: optimal (True) vs. respect (False) -> scope_intent
    - spec[1]: dependent (True) vs. independent (False) -> precedence_intent

    Args:
        decision (dict): The final decision from the BN.

    Returns:
        list: A list of booleans, e.g., [False, True].
    """
    # Default to the most conservative options: respect scope, keep precedence
    is_optimal = False
    is_dependent = True

    if 'scope_intent' in decision:
        is_optimal = (decision['scope_intent'] == 'global_optimization')

    if 'precedence_intent' in decision:
        is_dependent = (decision['precedence_intent'] == 'keep_precedence')

    return [is_optimal, is_dependent]


def generate_intents(base_path_prefix, reqs_data, evidence_data):
    """
    Runs the intent recognition pipeline for each request.
    """
    # --- Load Configuration and Knowledge Bases ---
    script_dir = Path(__file__).resolve().parent.parent
    config = load_json_file(script_dir / "config.json")
    cpt_lib = load_json_file(script_dir / config["file_paths"]["cpt_library"])
    q_lib = load_json_file(script_dir / config["file_paths"]["question_library"])

    asp_paths = config["file_paths"]["asp_programs"]
    asp_files_stage2 = [
        # The clingo API's ctl.load() expects a string path, not a Path object.
        # We convert them to strings here to prevent an AttributeError.
        str(script_dir / asp_paths["nodes"]),
        str(script_dir / asp_paths["stage2"])
    ]

    params = config["disambiguation_parameters"]

    final_intents = {}
    full_intent_data = {}

    for req_id, req_list in reqs_data["reqs"].items():
        logger.info(f"\n--- Processing Request ID: {req_id} ---")
        req_evidence = evidence_data[req_id]
        initial_evidence = req_evidence["initial_evidence"]
        answers = req_evidence["answers"]

        # The solver from hai_ext uses a different request type format
        request_type = "time_change" if len(req_list) == 2 else "resource_change"

        # 1. Run Intent Scoping to get BN structure and query variables
        query_vars, bn_structure, flat_evidence = determine_query_variables(
            request_type, initial_evidence, asp_files_stage2
        )

        # 2. Create the non-interactive answer provider
        answer_provider = create_answer_provider(answers, q_lib)

        # 3. Run the disambiguation engine
        disambiguation_result = run_iterative_disambiguation(
            initial_structure=bn_structure,
            initial_evidence=flat_evidence,
            query_variables=query_vars,
            cpt_library=cpt_lib,
            question_library=q_lib,
            max_iterations=params["max_iterations"],
            confidence_threshold=params["confidence_threshold"],
            answer_provider=answer_provider,
        )
        logger.info(f"Resolved Decision for {req_id}: {disambiguation_result['decision']}")

        # 4. Translate to solver format and store
        spec = translate_decision_to_spec(disambiguation_result['decision'])
        # The solver expects a list of intents for each request
        final_intents[req_id] = [spec]
        
        # 5. Store full result for analysis
        full_intent_data[req_id] = disambiguation_result

    return final_intents, full_intent_data


def run_intent_generation():
    """Main execution function for generating intents."""

    try:
        with open("gencfg.json") as f:
            gencfg = json.load(f)
    except FileNotFoundError:
        logger.critical("Error: gencfg.json not found.")
        sys.exit(1)

    inst_id_dir = Path(gencfg['inst_dir']) / gencfg['inst_id']

    # Loop through all instances defined in the config file
    for inst_prefix, ig_info in gencfg['igs'].items():
        ig_id = ig_info['ig_id']
        base_path_prefix = inst_id_dir / f"{inst_prefix}_{ig_id}"

        reqs_file = base_path_prefix.with_name(f"{base_path_prefix.name}_reqs.json")
        evidence_file = base_path_prefix.with_name(f"{base_path_prefix.name}_evidence.json")

        try:
            requests_data = load_json_file(reqs_file)
            evidence_data = load_json_file(evidence_file)
        except FileNotFoundError as e:
            logger.error(f"Error: Missing input file for {inst_prefix}: {e.filename}")
            logger.error("Please run previous generation steps first for this instance.")
            continue # Skip to the next instance

        logger.info(f"--- Generating intents for requests in: {reqs_file.name} ---")
        intent_data, full_data = generate_intents(base_path_prefix, requests_data, evidence_data)

        if intent_data:
            output_file = base_path_prefix.with_name(f"{base_path_prefix.name}_intent.json")
            with open(output_file, 'w') as f:
                json.dump(intent_data, f, indent=4)
            logger.info(f"  ✅ Successfully generated intents for {len(intent_data)} requests.")
            logger.info(f"  Saved to: {output_file}\n")

        if full_data:
            full_output_file = base_path_prefix.with_name(f"{base_path_prefix.name}_intent_full.json")
            with open(full_output_file, 'w') as f:
                json.dump(full_data, f, indent=4)
            logger.info(f"  Saved full intent logic/metrics to: {full_output_file}\n")


if __name__ == '__main__':
    setup_logging(logging.INFO)
    run_intent_generation()
