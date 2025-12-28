import json
import os
import sys
import random
from pathlib import Path
import argparse

# Add solver path robustly
solver_path = Path(__file__).resolve().parent.parent / 'solver'
sys.path.append(str(solver_path))

sys.path.append(str(Path(__file__).resolve().parent.parent))
from solver.asp_form import (load_file, parse_inst_predicates, parse_aux_predicates,
                      parse_initial_solution)


def generate_requests(base_path_prefix, num_requests=5, req_type_filter=None):
    """
    Generates random rescheduling requests for a given RCPSP instance.

    Args:
        base_path_prefix (str or Path): The base path and prefix for the
            instance files. e.g., 'instances/j30/j301_1'
        num_requests (int): The number of requests to generate.
        req_type_filter (str, optional): If 'time' or 'resource', generates
            only requests of that type.
 
    Returns:
        dict: A dictionary containing the generated requests in the format
              expected by the solver, or None on failure.
    """
    base_path = Path(base_path_prefix)

    # Construct file paths from the base prefix
    inst_file = base_path.with_name(f"{base_path.name}_inst.lp")
    aux_file = base_path.with_name(f"{base_path.name}_aux.lp")
    init_sol_file = base_path.with_name(f"{base_path.name}_sol_asp.lp")

    # Load and parse instance and solution data
    _inst = load_file(inst_file)
    _aux = load_file(aux_file)
    _init_sol = load_file(init_sol_file)

    preds = parse_inst_predicates(_inst)
    preds = parse_aux_predicates(_aux, preds)
    _preds_sol = parse_initial_solution(_init_sol)
    preds["start"] = {st.tid: st.tstep for st in _preds_sol["start"]}
    preds["total_dur"] = _preds_sol["total_dur"]

    # Get list of tasks that can be rescheduled (from rsreqs)
    available_tasks = list(preds["rsreqs"].keys())
    if not available_tasks:
        print("No reschedule-able tasks found in instance.")
        return None

    generated_reqs = {"reqs": {}, "labels": {}}

    for i in range(num_requests):
        req_id = f"req_{i:03d}"

        if req_type_filter:
            req_type = req_type_filter
        else:
            # Randomly choose request type: 70% time, 30% resource
            req_type = random.choices(["time", "resource"], weights=[0.7, 0.3], k=1)[0]

        # Pick a random task
        task_id = random.choice(available_tasks)
        current_start = preds["start"][task_id]

        # Generate a new start time (e.g., a delay of 1 to 20% of total duration)
        delay = random.randint(1, max(2, int(preds["total_dur"] * 0.2)))
        new_start_time = current_start + delay

        if req_type == "time":
            req_list = [task_id, new_start_time]
            label = "time_change"

        elif req_type == "resource":
            # Pick a random resource used by this task
            used_resources = list(preds["rsreqs"][task_id].keys())
            if not used_resources:
                # This task uses no resources, fallback to a time request
                req_list = [task_id, new_start_time]
                label = "time_change"
            else:
                resource_id = random.choice(used_resources)
                resource_limit = preds["limits"][resource_id]

                # Generate a new resource amount
                new_amount = random.randint(1, resource_limit)

                req_list = [task_id, new_start_time, resource_id, new_amount]
                label = "resource_change"

        generated_reqs["reqs"][req_id] = req_list
        generated_reqs["labels"][req_id] = label

    return generated_reqs


def run_request_generation():
    """Main execution function for generating requests."""
    parser = argparse.ArgumentParser(description="Generate rescheduling requests.")
    parser.add_argument(
        "--req_type",
        choices=["time", "resource"],
        help="If specified, generate only requests of this type."
    )
    args = parser.parse_args()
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

        print(f"--- Generating requests for instance: {base_path_prefix.name} ---")
        if args.req_type:
            print(f"  - Generating only '{args.req_type}' requests.")

        requests_data = generate_requests(base_path_prefix, num_requests=10, req_type_filter=args.req_type)

        if requests_data:
            output_file = base_path_prefix.with_name(f"{base_path_prefix.name}_reqs.json")
            with open(output_file, 'w') as f:
                json.dump(requests_data, f, indent=4)
            print(f"  Successfully generated {len(requests_data['reqs'])} requests.")
            print(f"  Saved to: {output_file}\n")


if __name__ == '__main__':
    run_request_generation()
