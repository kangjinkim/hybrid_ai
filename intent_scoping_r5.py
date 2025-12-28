import clingo
import os
import sys
import json
import logging
from .iterative_r9 import run_iterative_disambiguation, load_json_file
from .logger_config import setup_logging

logger = logging.getLogger(__name__)


def run_asp_synthesizer(asp_program_files, initial_evidence_facts):
    """
    Runs the ASP solver with the knowledge base and initial evidence.

    Args:
        asp_program_files (list): File paths to the ASP knowledge base files.
        initial_evidence_facts (list): A list of strings, where each string is
            an ASP fact.

    Returns:
        dict: A dictionary with parsed results from the ASP solver, including
        'causes', 'ambiguous_intents', and 'query_priorities'.
    """
    ctl = clingo.Control()
    for f in asp_program_files:
        ctl.load(f)
    for fact in initial_evidence_facts:
        ctl.add("base", [], fact)
    ctl.ground([("base", [])])

    parsed_results = {
        "causes": [], "ambiguous_intents": [], "query_priorities": {}
    }
    model_found = False
    with ctl.solve(yield_=True) as handle:
        # Iterate over models found by the solver.
        # We only process the first model, as our logic assumes one answer set.
        for model in handle:
            for atom in model.symbols(shown=True):
                name = atom.name
                args = atom.arguments
                num_args = len(args)

                if name == "causes" and num_args == 2:
                    parent = str(args[0])
                    child = str(args[1])
                    parsed_results["causes"].append((parent, child))
                elif name == "ambiguous_intent" and num_args == 1:
                    intent = str(args[0])
                    parsed_results["ambiguous_intents"].append(intent)
                elif name == "query_priority" and num_args == 2:
                    intent = str(args[0])
                    priority = args[1].number
                    parsed_results["query_priorities"][intent] = priority
            model_found = True
            break  # Stop after the first model.

    if not model_found:
        logger.warning("ASP solver did not find a stable model for the given facts.")

    return parsed_results


def determine_query_variables(request_type, initial_evidence, asp_files):
    """
    The main orchestrator for the Intent Scoping step.

    This function converts the initial evidence into ASP facts, runs the
    ASP synthesizer to determine ambiguous intents and the causal
    structure of the Bayesian network, and prepares the data for the
    disambiguation engine.

    Args:
        request_type (str or list): The category of the user's request
            (e.g., "general_modification").
        initial_evidence (dict): A nested dictionary of contextual evidence.
        asp_files (list): A list of file paths for the ASP programs.

    Returns:
        A tuple containing:
        - A sorted list of ambiguous intent variables to be queried.
        - The initial structure of the Bayesian network as a list of edges.
        - A flattened dictionary of the initial evidence.
    """
    logger.info(
        f"--- Step 3: Intent Scoping for Request Type: '{request_type}' ---"
    )

    asp_evidence = [
        f"evidence({source}, {factor}, {value})."
        for source, factors in initial_evidence.items()
        for factor, value in factors.items()
    ]
    
    # Allow for single or multiple request types
    if request_type:
        if isinstance(request_type, list):
            request_types = request_type
        else:
            request_types = [request_type]
        for r_type in request_types:
            asp_evidence.append(f"request_type({r_type}).")

    logger.info(f"Initial ASP Facts:\n{asp_evidence}")

    asp_results = run_asp_synthesizer(asp_files, asp_evidence)

    ambiguous_intents = asp_results.get("ambiguous_intents", [])
    priorities = asp_results.get("query_priorities", {})
    sorted_query_variables = sorted(
        ambiguous_intents, 
        key=lambda intent: priorities.get(intent, 99)
    )

    logger.info(f"ASP determined ambiguous intents: {ambiguous_intents}")
    logger.info(
        f"Sorted query variables for engine: {sorted_query_variables}"
    )

    flattened_evidence = {
        factor: value
        for source, factors in initial_evidence.items()
        for factor, value in factors.items()
    }
    
    return (
        sorted_query_variables,
        asp_results.get("causes", []),
        flattened_evidence,
    )


def prompt_for_request_category(request_options):
    """
    Prompts the user to select one or more request categories.

    Args:
        request_options: A dictionary mapping choice numbers to request details.

    Returns:
        A single request category string if one is chosen, or a list of strings
        if multiple are selected.
    """
    print(f"\nPlease choose a request category to simulate:")
    for key, (name, desc) in request_options.items():
        print(
            f"  {key}: {name.replace('_', ' ').title()} - {desc}"
        )

    while True:
        prompt = (
            "Enter your choice(s), comma-separated (e.g., 1,4): "
        )
        choices_str = input(prompt)
        choices = [c.strip() for c in choices_str.split(',')]
        if all(c in request_options for c in choices):
            selected_requests = [request_options[c][0] for c in choices]
            # Return a single string if one choice, otherwise a list
            if len(selected_requests) == 1:
                return selected_requests[0]
            return selected_requests
        print("Invalid choice(s). Please try again.")


def transform_evidence_structure(evidence_from_file):
    """
    Transforms evidence from the file structure (context, user_profile, system)
    to the structure expected by the ASP logic (environment, history, request).

    Args:
        evidence_from_file (dict): The 'initial_evidence' dict from a _evidence.json file.

    Returns:
        dict: A dictionary with the transformed structure.
    """
    transformed = {
        "environment": evidence_from_file.get("context", {}),
        "history": evidence_from_file.get("user_profile", {}),
        "request": {}, # For factors derived from the request itself
        "system": evidence_from_file.get("system", {})
    }
    # Move task_priority from 'environment' to 'request' as per original config structure
    if "task_priority" in transformed["environment"]:
        transformed["request"]["task_priority"] = transformed["environment"].pop("task_priority")

    return transformed


def run_interactive_intent_recognition(initial_evidence_from_context=None, pre_canned_answers=None):
    """
    Orchestrates the full interactive intent recognition process.
    Can be run standalone (prompts for all info) or called with pre-loaded data.
    """

    # Configure logging for the entire application. Use DEBUG for development.
    setup_logging(logging.DEBUG)

    script_dir = os.path.dirname(os.path.abspath(__file__))
    config_path = os.path.join(script_dir, "config.json")
    
    config = None
    try:
        with open(config_path, 'r') as f:
            content = f.read()
            if not content:
                logger.critical(
                    f"Configuration file '{config_path}' is empty. "
                    f"Please ensure it is correctly populated."
                )
                exit(1)
            config = json.loads(content)
    except FileNotFoundError:
        logger.critical(
            f"Configuration file 'config.json' not found at path: "
            f"{config_path}"
        )
        exit(1)
    except json.JSONDecodeError as e:
        logger.critical(
            f"Error parsing configuration file '{config_path}': {e}. "
            f"Please check for syntax errors."
        )
        exit(1)

    # Extract config values
    request_options = config["request_options"]
    disambiguation_params = config["disambiguation_parameters"]
    file_paths = config["file_paths"]

    MAX_ITERATIONS = disambiguation_params["max_iterations"]
    CONFIDENCE_THRESHOLD = disambiguation_params["confidence_threshold"]

    # --- Step 1: Get Initial Evidence & Request Type ---
    if initial_evidence_from_context is None:
        # Standalone mode: Use config evidence and prompt for request type
        initial_evidence = config["initial_evidence"]
        initial_request_category = prompt_for_request_category(request_options)
    else:
        # Called from pipeline: Transform evidence and derive request type
        initial_evidence = transform_evidence_structure(initial_evidence_from_context)
        if initial_evidence.get("system", {}).get("is_time_related") == "yes":
            initial_request_category = "time_change"
        else:
            initial_request_category = "resource_change"

    # --- File Path Resolution ---
    cpt_lib_path = os.path.join(script_dir, file_paths["cpt_library"])
    cpt_lib = load_json_file(cpt_lib_path)
    q_lib_path = os.path.join(script_dir, file_paths["question_library"])
    q_lib = load_json_file(q_lib_path)

    # Load ASP files based on the new modular structure
    asp_paths = file_paths["asp_programs"]
    asp_files_nodes = os.path.join(script_dir, asp_paths["nodes"])
    asp_files_stage1 = [
        asp_files_nodes, os.path.join(script_dir, asp_paths["stage1"])
    ]
    asp_files_stage2 = [
        asp_files_nodes, os.path.join(script_dir, asp_paths["stage2"])
    ]

    final_decision = {}
    bn_history = []  # Initialize to ensure it's always defined
    # --- Staged Execution ---
    if initial_request_category == "general_modification":
        # --- Stage 1: Classify the general request ---
        logger.info("\n--- Stage 1: Classifying Initial Vague Request ---")
        q_vars_s1, bn_s1, ev_s1 = determine_query_variables(
            initial_request_category,
            initial_evidence,
            asp_files_stage1,
        )

        logger.info(f"\nBN Structure (Stage 1): {bn_s1}")
        logger.info(f"Initial Evidence (Stage 1): {ev_s1}")

        # Run disambiguation to determine the category
        s1_results = run_iterative_disambiguation(
            initial_structure=bn_s1,
            initial_evidence=ev_s1,
            query_variables=q_vars_s1,
            cpt_library=cpt_lib,
            question_library=q_lib,
            max_iterations=MAX_ITERATIONS,
            confidence_threshold=CONFIDENCE_THRESHOLD,
            answer_provider=pre_canned_answers,
        )
        resolved_cat_decision = s1_results["decision"]
        resolved_category = resolved_cat_decision.get("request_category_intent")

        if not resolved_category:
            logger.error("Could not resolve request category in Stage 1.")
            final_decision = {"error": "Stage 1 failed to resolve category"}
        else:
            logger.info(
                "\n✅ Stage 1 Complete. Resolved Category: '%s'",
                resolved_category,
            )

            # --- Stage 2: Resolve specific intents based on the category ---
            logger.info("\n--- Stage 2: Resolving Specific Intents ---")

            category_map = {
                "time_only": "time_change",
                "resource_only": "resource_change",
                "time_and_resource": ["time_change", "resource_change"],
            }

            # Add Stage 1 result as new evidence for Stage 2
            updated_evidence = initial_evidence.copy()
            updated_evidence.setdefault("system", {})[
                "request_category_intent"
            ] = resolved_category

            # The evidence fact now triggers the rules in Stage 2.
            q_vars_s2, bn_s2, ev_s2 = determine_query_variables(
                None,  # Pass None; request_type is derived inside ASP now
                updated_evidence,
                asp_files_stage2,
            )

            logger.info(f"\nBN Structure (Stage 2): {bn_s2}")
            logger.info(f"Initial Evidence (Stage 2): {ev_s2}")

            s2_results = run_iterative_disambiguation(
                initial_structure=bn_s2,
                initial_evidence=ev_s2,
                query_variables=q_vars_s2,
                cpt_library=cpt_lib,
                question_library=q_lib,
                max_iterations=MAX_ITERATIONS,
                confidence_threshold=CONFIDENCE_THRESHOLD,
                answer_provider=pre_canned_answers,
            )
            final_decision = s2_results["decision"]
            bn_history = s2_results["history"]
    else:
        # --- Single-Stage Execution (for specific, non-general requests) ---
        logger.info("\n--- Single-Stage Intent Recognition ---")
        query_vars, bn_structure, flat_evidence = determine_query_variables(
            initial_request_category,
            initial_evidence,
            asp_files_stage2,  # Specific requests use Stage 2 logic directly
        )

        logger.info(f"\nBN Structure passed to engine: {bn_structure}")
        logger.info(f"Initial Evidence passed to engine: {flat_evidence}")

        results = run_iterative_disambiguation(
            initial_structure=bn_structure,
            initial_evidence=flat_evidence,
            query_variables=query_vars,
            cpt_library=cpt_lib,
            question_library=q_lib,
            max_iterations=MAX_ITERATIONS,
            confidence_threshold=CONFIDENCE_THRESHOLD,
            answer_provider=pre_canned_answers,
        )
        final_decision = results["decision"]
        bn_history = results["history"] # Keep this for interactive mode logging

    logger.info("\n===================================")
    logger.info(f"✅ Final Decision Reached: {final_decision}")
    logger.info("===================================")

    return results # Return the full dictionary


if __name__ == "__main__":
    # Add the project root to sys.path to allow for absolute imports
    # from other modules, maintaining consistency with how other scripts run.
    project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir))
    sys.path.insert(0, project_root)

    # This allows the script to be run directly for an interactive session,
    # preserving its original functionality.
    run_interactive_intent_recognition()
