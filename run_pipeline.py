import sys
import subprocess
from pathlib import Path
import logging
import json
import random
import argparse
# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="[%(levelname)s - %(name)s] %(message)s", # Changed format
    stream=sys.stdout,
)
logger = logging.getLogger("PIPELINE")

from generation.default_instance import bootstrap_if_needed

def run_script(script_path, cwd, extra_args=None):
    """
    Runs a Python script as a subprocess and checks for errors.

    Args:
        script_path (Path): The path to the Python script to run.
        cwd (Path): The working directory for the subprocess.
        extra_args (list, optional): A list of additional command-line arguments for the script.

    Returns:
        bool: True if successful, False otherwise.
    """
    logger.info(f"--- Running script: {script_path.name} ---")
    command = [sys.executable, str(script_path)]
    if extra_args:
        command.extend(extra_args)
    try:
        # Removed capture_output=True to allow real-time streaming of output.
        # This is crucial for providing immediate feedback for long-running
        # processes like the solver, preventing the appearance of a hang.
        result = subprocess.run(
            command,
            cwd=cwd,
            check=True,
        )
        logger.info(f"--- Finished script: {script_path.name} ---")
        return True
    except subprocess.CalledProcessError as e:
        logger.error(f"!!! FAILED to run script: {script_path.name} !!!")
        logger.error(f"Return code: {e.returncode}")
        # Stdout/Stderr are not captured as they are streamed directly to the console.
        # No need to print e.stdout or e.stderr here.
        return False
    except FileNotFoundError:
        logger.error(f"!!! SCRIPT NOT FOUND: {script_path} !!!")
        return False

def handle_list_argument(args, script_dir):
    """Handles the --list command-line argument to show available items."""
    gencfg_path = script_dir / "gencfg.json"
    if not gencfg_path.exists():
        logger.error("`gencfg.json` not found. Please run the 'generate' stage first to create instances.")
        sys.exit(1)

    with open(gencfg_path) as f:
        gencfg = json.load(f)

    if args.list == "instances":
        logger.info("Available instances:")
        for inst_id in gencfg.get("igs", {}).keys():
            print(f"- {inst_id}")

    elif args.list == "requests":
        if not args.instance:
            logger.error("Listing requests requires specifying an instance with `--instance <ID>`.")
            logger.info("Use `--list instances` to see available instance IDs.")
            sys.exit(1)
        
        if args.instance not in gencfg.get("igs", {}):
            logger.error(f"Instance '{args.instance}' not found in gencfg.json.")
            sys.exit(1)

        inst_id_dir = script_dir / gencfg['inst_dir'] / gencfg['inst_id']
        ig_id = gencfg['igs'][args.instance]['ig_id']
        base_path_prefix = inst_id_dir / f"{args.instance}_{ig_id}"
        reqs_file = base_path_prefix.with_name(f"{base_path_prefix.name}_reqs.json")

        if not reqs_file.exists():
            logger.error(f"Request file not found: {reqs_file}")
            logger.error("Ensure the 'generate' stage has been run for this instance.")
            sys.exit(1)
        
        with open(reqs_file) as f:
            requests_data = json.load(f)
        
        logger.info(f"Available requests for instance '{args.instance}':")
        for req_id in requests_data.get("reqs", {}).keys():
            print(f"- {req_id}")

    elif args.list == "intents":
        if not args.instance or not args.request:
            logger.error("Listing intents requires specifying an instance with `--instance <ID>` and a request with `--request <ID>`.")
            sys.exit(1)

        if args.instance not in gencfg.get("igs", {}):
            logger.error(f"Instance '{args.instance}' not found in gencfg.json.")
            sys.exit(1)

        inst_id_dir = script_dir / gencfg['inst_dir'] / gencfg['inst_id']
        ig_id = gencfg['igs'][args.instance]['ig_id']
        base_path_prefix = inst_id_dir / f"{args.instance}_{ig_id}"
        intent_file = base_path_prefix.with_name(f"{base_path_prefix.name}_intent.json")

        if not intent_file.exists():
            logger.error(f"Intent file not found: {intent_file}")
            logger.error("Ensure the 'generate' stage has been run for this instance.")
            sys.exit(1)
            
        with open(intent_file) as f:
            intent_data = json.load(f)

        if args.request not in intent_data:
            logger.error(f"Request '{args.request}' not found in intent file for instance '{args.instance}'.")
            sys.exit(1)
            
        logger.info(f"Available intents for request '{args.request}' in instance '{args.instance}':")
        intents = intent_data[args.request]
        for i, intent_spec in enumerate(intents):
            print(f"- Index {i}: {intent_spec}")

def main():
    """
    Main function to orchestrate the entire generation and solving pipeline.
    """
    parser = argparse.ArgumentParser(
        description="Run the intent recognition data generation and solving pipeline."
    )
    parser.add_argument(
        "stage",
        nargs="?",
        choices=["all", "generate", "solve", "add"],
        default="all",
        help="Specify which part of the pipeline to run: 'generate' (creates requests, evidence, intents), "
             "'solve' (runs rescheduling), 'add' (adds a new instance to the set), "
             "or 'all' (runs both generate and solve). Default is 'all'."
    )
    parser.add_argument(
        "--list",
        choices=["instances", "requests", "intents"],
        help="List available items and exit. Use with --instance and --request to specify context."
    )
    parser.add_argument(
        "--instance",
        type=str,
        help="Specify an instance ID to use for listing or solving."
    )
    parser.add_argument(
        "--request",
        type=str,
        help="Specify a request ID to use for listing or solving. Requires --instance."
    )
    parser.add_argument(
        "--intent", "--intent_idx",
        dest="intent_idx", # Ensure the value is stored in args.intent_idx
        type=int,
        help="For the 'solve' stage, specify the index of the intent for a request (e.g., 0). "
             "Requires --request."
    )
    parser.add_argument(
        "--random",
        action="store_true",
        help="For the 'solve' stage, select a random instance, request, and intent to process. "
             "Conflicts with --instance, --request, and --intent."
    )
    parser.add_argument(
        "--req_type",
        choices=["time", "resource"],
        help="For the 'generate' stage, specify a specific type of request to generate (e.g., 'time'). "
             "If not provided, requests will be generated randomly."
    )
    args = parser.parse_args()

    script_dir = Path(__file__).resolve().parent
    logger.info(f"Working directory: {script_dir}")

    # Handle listing operations first, as they don't run the main pipeline.
    if args.list:
        handle_list_argument(args, script_dir)
        sys.exit(0)

    # If not listing, proceed with the selected stage.
    logger.info(f"Running stage: {args.stage.upper()}")

    # --- Add Instance Stage ---
    if args.stage == 'add':
        logger.info("\n>>> Starting Add Instance Stage <<<")
        logger.info("This will add a single new instance to the existing configuration.")
        add_instance_script = script_dir / "generation" / "default_instance.py"
        if not run_script(add_instance_script, cwd=script_dir, extra_args=["--add"]):
            logger.error("Failed to add a new instance.")
            sys.exit(1)
        logger.info("\n✅✅✅ Add instance stage completed successfully! ✅✅✅")
        # The 'add' stage is standalone, so we exit after it's done.
        sys.exit(0)

    # --- Phase 0 Check: Ensure solver has been moved ---
    solver_script_path = script_dir / "solve_reschedule_milp.py"
    if not solver_script_path.exists():
        logger.error(f"Solver script not found: {solver_script_path}")
        logger.error("Please ensure you have completed Phase 0: Project Unification by moving the solver files.")
        sys.exit(1)

    # --- Generation Stage ---
    if args.stage in ['all', 'generate']:
        logger.info("\n>>> Starting Generation Stage <<<")

        # Phase 1 & 2: Bootstrap instances and initial solutions if needed.
        # This will check for gencfg.json and all required files, and create them if missing.
        logger.info("--- Checking for instances and initial solutions (bootstrapping if needed) ---")
        bootstrap_if_needed()
        logger.info("--- Instance and solution check complete ---")
            
        generation_dir = script_dir / "generation"
        generation_scripts = [
            (generation_dir / "generate_requests.py", "Request Generation"),
            (generation_dir / "generate_evidence.py", "Evidence Generation"),
            (generation_dir / "generate_intents.py", "Intent Generation"),
        ]

        for script_path, phase_name in generation_scripts:
            logger.info(f"\n>>> Starting Phase: {phase_name} <<<")
            
            extra_args = []
            if script_path.name == "generate_requests.py" and args.req_type:
                extra_args.extend(["--req_type", args.req_type])

            if not run_script(script_path, cwd=script_dir, extra_args=extra_args if extra_args else None):
                logger.error(f"Generation stage failed at phase: {phase_name}")
                sys.exit(1)
        
        logger.info("\n✅✅✅ Generation stage completed successfully! ✅✅✅")

    # --- Solving Stage ---
    if args.stage in ['all', 'solve']:
        logger.info("\n>>> Starting Solving Stage <<<")
        
        # Check if gencfg.json exists, which is a prerequisite for solving.
        if not (script_dir / "gencfg.json").exists():
            logger.error("`gencfg.json` not found. Please run the 'generate' stage first.")
            sys.exit(1)
            
        phase_name = "Reschedule Solving"
        logger.info(f"\n>>> Starting Phase: {phase_name} <<<")

        solve_args = []
        if args.random:
            if args.instance or args.request or args.intent_idx is not None:
                logger.error("The --random flag cannot be used with --instance, --request, or --intent_idx.")
                sys.exit(1)

            logger.info("--- Selecting a random target for solving ---")
            gencfg_path = script_dir / "gencfg.json"
            if not gencfg_path.exists():
                logger.error("`gencfg.json` not found. Cannot select a random target.")
                sys.exit(1)
            with open(gencfg_path) as f:
                gencfg = json.load(f)

            # 1. Pick random instance
            available_instances = list(gencfg.get("igs", {}).keys())
            if not available_instances:
                logger.error("No instances found in gencfg.json.")
                sys.exit(1)
            random_instance_id = random.choice(available_instances)

            # 2. Pick random request
            inst_id_dir = script_dir / gencfg['inst_dir'] / gencfg['inst_id']
            ig_id = gencfg['igs'][random_instance_id]['ig_id']
            base_path_prefix = inst_id_dir / f"{random_instance_id}_{ig_id}"
            reqs_file = base_path_prefix.with_name(f"{base_path_prefix.name}_reqs.json")
            if not reqs_file.exists():
                logger.error(f"Request file not found for randomly selected instance '{random_instance_id}': {reqs_file}")
                sys.exit(1)
            with open(reqs_file) as f:
                requests_data = json.load(f)
            available_requests = list(requests_data.get("reqs", {}).keys())
            if not available_requests:
                logger.error(f"No requests found for instance '{random_instance_id}'.")
                sys.exit(1)
            random_request_id = random.choice(available_requests)

            # 3. Pick random intent
            intent_file = base_path_prefix.with_name(f"{base_path_prefix.name}_intent.json")
            if not intent_file.exists():
                logger.error(f"Intent file not found for instance '{random_instance_id}': {intent_file}")
                sys.exit(1)
            with open(intent_file) as f:
                intent_data = json.load(f)
            intents_for_request = intent_data.get(random_request_id, [])
            if not intents_for_request:
                logger.error(f"No intents found for request '{random_request_id}' in instance '{random_instance_id}'.")
                sys.exit(1)
            random_intent_idx = random.randint(0, len(intents_for_request) - 1)

            logger.info(f"Randomly selected target:")
            logger.info(f"  - Instance:   {random_instance_id}")
            logger.info(f"  - Request:    {random_request_id}")
            logger.info(f"  - Intent Idx: {random_intent_idx}")

            solve_args.extend(["--instance", random_instance_id, "--request", random_request_id, "--intent_idx", str(random_intent_idx)])
        else:
            # Logic for manually specified targets
            if args.instance:
                solve_args.extend(["--instance", args.instance])
            if args.request:
                if not args.instance:
                    logger.error("--request requires --instance to be specified.")
                    sys.exit(1)
                solve_args.extend(["--request", args.request])
            if args.intent_idx is not None:
                if not args.request:
                    logger.error("--intent_idx requires --request to be specified.")
                    sys.exit(1)
                solve_args.extend(["--intent_idx", str(args.intent_idx)])

        if not run_script(solver_script_path, cwd=script_dir, extra_args=solve_args):
            logger.error(f"Solving stage failed at phase: {phase_name}")
            sys.exit(1)

    if args.stage == 'all':
        logger.info("\n=================================================")
        logger.info("✅✅✅ End-to-end pipeline completed successfully! ✅✅✅")
        logger.info("=================================================")

if __name__ == "__main__":
    main()
