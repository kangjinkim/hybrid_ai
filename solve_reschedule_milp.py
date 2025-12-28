from pulp import *
import os.path
import os
import sys
from pathlib import Path

# Add the project's root directory to sys.path. 
# We add the CURRENT directory (hybrid_ai_framework) to sys.path to ensure we use local modified files.
project_root = Path(__file__).resolve().parent
sys.path.insert(0, str(project_root))

import errno
import time
import json
import argparse
from collections import defaultdict
import matplotlib.pyplot as plt

# Imports from local modules
from determine_request_type import determine_req_type, check_if_valid_type

# --- FIX for ModuleNotFoundError ---
from generation import generate_instance
sys.modules['instance'] = generate_instance
# --- END FIX ---

# Imports from local 'solver' subpackage
from solver.asp_form import load_file, parse_inst_predicates, parse_aux_predicates, parse_initial_solution
from solver.rcpsp import RCPSP
from solver.reschedule import Reschedule as Resche

# Imports from other local modules
from request import Request
from decision_rules import postpone_dt, resource_change_dt
from visualize import visualize

def get_intent_description(intent_spec):
    """Translates the boolean intent spec into a human-readable string."""
    if not isinstance(intent_spec, list) or len(intent_spec) < 2:
        return "Unknown Intent"
    
    # spec[0]: optimal (True) vs. respect (False)
    # spec[1]: dependent (True) vs. independent (False)
    scheduling_mode = "Optimal (re-solve for best makespan)" if intent_spec[0] else "Respectful (minimize changes to other tasks)"
    precedence_handling = "Dependent (maintain precedence links)" if intent_spec[1] else "Independent (isolate task from dependencies)"
    
    return f"Decoded Intent: {scheduling_mode}, {precedence_handling}"

def load_gencfg_once(gencfg_file):
    # load gencfg file
    gencfg_file = f"./gencfg.json"
    if os.path.exists(gencfg_file):
        with open(gencfg_file) as f:
            gencfg = json.load(f)
    else:
        print(f"{gencfg_file} doesn't exist!")
        sys.exit()

    return gencfg

def load_instances_resche_milp(gencfg):
    inst_id = gencfg["inst_id"]
    inst_dir = gencfg["inst_dir"]
    inst_id_dir = f"{inst_dir}/{gencfg['inst_id']}"

    inst = {}
    inst["sol_file"] = f"{inst_id_dir}_resche_milp_inst.json"
    #inst["init_sol_file"] = f"{inst_id_dir}_sol_asp.lp"
    inst["inst_id"] = f"{gencfg['inst_id']}"
    inst["task_max_count"] = f"{gencfg['task_max_count']}"
    inst["num_of_insts"] = f"{gencfg['num_of_insts']}"
    inst["inst_count_max"] = f"{gencfg['inst_count_max']}"
    inst["resource_quarter"] = f"{gencfg['resource_quarter']}"
    inst["resource_type_count"] = f"{gencfg['resource_type_count']}"
    #inst["igs"] = f"{gencfg['igs']}"
    inst["igs"] = {}

    return inst

def write_solution(gencfg, inst):
    sol_file = inst["sol_file"]
    sol = inst
    with open(sol_file, 'w') as f:
        json.dump(sol, f, indent=4, sort_keys=True)

def write_each_solution(buff, sol_file):
    with open(sol_file, 'w') as f:
        f.writelines(buff)

def op_code00_postpone_routine(reschedule):
    # respect and independent (F and F)

    task, timestep = reschedule.request.task, reschedule.request.desired_time

    reschedule.unlink_precedence_relation()

    reschedule.setup_problem()

    resp1 = reschedule.gather_respected_tasks()
    #reschedule.adjust_resource_margin()
    dep1, resp2 = reschedule.classify_dependents()
    resp3, dep3 = reschedule.gather_respected_after(resp1 | resp2, dep1)

    for ti in resp3 - set([task]):
        reschedule.prob += reschedule.x[(ti, reschedule.start[ti])] == 1

    reschedule.prob += reschedule.x[(task, timestep)] == 1

    reschedule.solve()

    return reschedule

def op_code01_postpone_routine(reschedule):
    # optimal and independent (T and F)

    task, timestep = reschedule.request.task, reschedule.request.desired_time

    reschedule.unlink_precedence_relation()

    reschedule.setup_problem()

    reschedule.prob += reschedule.x[(task, timestep)] == 1

    reschedule.solve()

    return reschedule

def op_code10_postpone_routine(reschedule):
    # respect and dependent (F and T)

    task, timestep = reschedule.request.task, reschedule.request.desired_time

    reschedule.setup_problem()

    resp1 = reschedule.gather_respected_tasks()
    #reschedule.adjust_resource_margin()
    dep1, resp2 = reschedule.classify_dependents()
    resp3, dep3 = reschedule.gather_respected_after(resp1 | resp2, dep1)

    for ti in resp3 - set([task]):
        reschedule.prob += reschedule.x[(ti, reschedule.start[ti])] == 1

    reschedule.prob += reschedule.x[(task, timestep)] == 1

    reschedule.solve()

    return reschedule

def op_code11_postpone_routine(reschedule):
    # optimal and dependent (T and T)

    task, timestep = reschedule.request.task, reschedule.request.desired_time

    reschedule.setup_problem()

    reschedule.prob += reschedule.x[(task, timestep)] == 1

    reschedule.solve()

    return reschedule

def op_code00_resource_routine(reschedule):
    # respect and independent (F and F)
    task, timestep = reschedule.request.task, reschedule.request.desired_time

    reschedule.unlink_precedence_relation()

    reschedule.setup_problem()

    resp1 = reschedule.gather_respected_tasks()
    #reschedule.adjust_resource_margin()
    dep1, resp2 = reschedule.classify_dependents()
    resp3, dep3 = reschedule.gather_respected_after(resp1 | resp2, dep1)

    for ti in resp3 - set([task]):
        reschedule.prob += reschedule.x[(ti, reschedule.start[ti])] == 1

    reschedule.prob += reschedule.x[(task, timestep)] == 1

    reschedule.solve()

    return reschedule

def op_code01_resource_routine(reschedule):
    # optimal and independent (T and F)

    task, timestep = reschedule.request.task, reschedule.request.desired_time

    reschedule.unlink_precedence_relation()

    reschedule.setup_problem()

    reschedule.prob += reschedule.x[(task, timestep)] == 1

    reschedule.solve()

    return reschedule

def op_code10_resource_routine(reschedule):
    # respect and dependent (F and T)

    task, timestep = reschedule.request.task, reschedule.request.desired_time

    reschedule.setup_problem()

    resp1 = reschedule.gather_respected_tasks()
    #reschedule.adjust_resource_margin()
    dep1, resp2 = reschedule.classify_dependents()
    resp3, dep3 = reschedule.gather_respected_after(resp1 | resp2, dep1)

    for ti in resp3 - set([task]):
        reschedule.prob += reschedule.x[(ti, reschedule.start[ti])] == 1

    reschedule.prob += reschedule.x[(task, timestep)] == 1

    reschedule.solve()

    return reschedule

def op_code11_resource_routine(reschedule):
    # optimal and dependent (T and T)

    task, timestep = reschedule.request.task, reschedule.request.desired_time

    reschedule.setup_problem()

    reschedule.prob += reschedule.x[(task, timestep)] == 1

    reschedule.solve()

    return reschedule

def calculate_projected_usage(r_rsch):
    """Calculates the projected resource usage and identifies contributing tasks."""
    req = r_rsch.request
    task_id = req.task
    desired_time = req.desired_time
    
    projected_usage = defaultdict(int)
    usage_contributors = defaultdict(list) # New: track which tasks use resources

    # 1. Add usage from the requested task at its new time.
    # Use .copy() to avoid modifying the original predicates dictionary.
    req_task_usage = r_rsch.predicates.get('rsreqs', {}).get(task_id, {}).copy()

    # For resource requests, we must use the NEW requested amount for the check.
    if req.rtype == "resource_req":
        req_task_usage[req.required_resource] = req.resource_amount

    for res, amount in req_task_usage.items():
        projected_usage[res] += amount
        usage_contributors[res].append(task_id)

    # 2. Add usage from all other tasks that are active at the desired time.
    for other_task_id, start_time in r_rsch.start.items():
        if other_task_id == task_id:
            continue
        end_time = start_time + r_rsch.predicates.get('durs', {}).get(other_task_id, 0)
        if start_time <= desired_time < end_time:
            other_task_usage = r_rsch.predicates.get('rsreqs', {}).get(other_task_id, {})
            for res, amount in other_task_usage.items():
                projected_usage[res] += amount
                if other_task_id not in usage_contributors[res]:
                    usage_contributors[res].append(other_task_id)
    
    return projected_usage, usage_contributors

#def check_pre_solve_feasibility(r_rsch, intent_spec):
#    """
#    Performs quick checks for obvious infeasibility before calling the solver.
#    The strictness of the checks depends on the user's intent.
#
#    - Precedence Check: Fails if 'dependent' and the new time violates predecessor constraints.
#    - Resource Check: Fails if 'respectful' and the new time causes a resource overload
#                      (since other tasks cannot be moved).
#    """
#    is_optimal, is_dependent = intent_spec
#    req = r_rsch.request
#    task_id = req.task
#    desired_time = req.desired_time
#    task_obj = r_rsch.tasks_dict.get(task_id)
#
#    # --- 1. Precedence Violation Check (for 'Dependent' intents: op_11, op_10) ---
#    if is_dependent:
#        if not task_obj:
#            return False, f"Cannot perform precedence check: Task object for {task_id} not found."
#        
#        starts = r_rsch.start
#        durs = r_rsch.predicates.get('durs', {})
#        for pred in task_obj.pred:
#            pred_finish_time = starts.get(pred.tid, 0) + durs.get(pred.tid, 0)
#            if desired_time < pred_finish_time:
#                reason = (f"Precedence violation due to 'Dependent' intent."
#                          f"\n    - Task {task_id} cannot start at {desired_time} because its predecessor {pred.tid} only finishes at {pred_finish_time}.")
#                return False, reason
#
#    # --- 2. Resource Conflict Check (for 'Respectful' intents: op_10, op_00) ---
#    if not is_optimal:
#        projected_usage, usage_contributors = calculate_projected_usage(r_rsch)
#        limits = r_rsch.predicates.get('limits', {})
#
#        for res, usage in projected_usage.items():
#            if res in limits and usage > limits[res]:
#                # In 'Respectful' mode, other tasks are fixed. A resource conflict at the
#                # desired time is therefore a definitive failure, as the solver cannot
#                # move other tasks to resolve it.
#                conflicting_tasks = sorted(usage_contributors.get(res, []))
#                reason = (f"Resource conflict due to 'Respectful' intent at time {desired_time}."
#                          f"\n    - Resource {res}: Projected usage ({usage}) exceeds limit ({limits[res]})."
#                          f"\n    - Contributing tasks at this time: {conflicting_tasks}.")
#                return False, reason
#
#    # If neither of the above checks triggered a failure, the request is plausible enough
#    # to pass to the full solver.
#    return True, "Pre-check passed. Handing over to the MILP solver for a full feasibility check."


def check_pre_solve_feasibility(r_rsch, intent_spec):
    """
    Performs quick checks for obvious infeasibility before calling the solver.
    This check is now more robust and intent-aware.

    - Earliest Start Time (EST) Check (Universal): Calculates the true EST based on the
      full precedence chain. A request is infeasible if the desired time is before this EST.
      This is a hard constraint valid for ALL op_codes.

    - Resource Check ('Respectful' mode only): Fails if the new time causes a resource
      overload, as other tasks are frozen and cannot be moved to resolve the conflict.
    """
    is_optimal, is_dependent = intent_spec
    req = r_rsch.request
    task_id = req.task
    desired_time = req.desired_time

    # --- 1. Earliest Start Time (EST) Check (Valid for ALL intents) ---
    # This is a fundamental project constraint that no rescheduling can violate.
    earliest_start_time = r_rsch.calculate_earliest_start_time(task_id)
    if desired_time < earliest_start_time:
        reason = (f"Precedence violation: Desired start time is fundamentally too early."
                  f"\n    - Task {task_id} cannot start at time {desired_time}."
                  f"\n    - Its calculated Earliest Start Time (based on all predecessors) is {earliest_start_time}.")
        return False, reason

    # --- 2. Resource Conflict Check (Only for 'Respectful' intents: op_10, op_00) ---
    # This check is only valid when other tasks are not allowed to move.
    if not is_optimal:
        projected_usage, usage_contributors = calculate_projected_usage(r_rsch)
        limits = r_rsch.predicates.get('limits', {})

        for res, usage in projected_usage.items():
            if res in limits and usage > limits[res]:
                conflicting_tasks = sorted(usage_contributors.get(res, []))
                reason = (f"Resource conflict due to 'Respectful' intent at time {desired_time}."
                          f"\n    - Resource {res}: Projected usage ({usage}) exceeds limit ({limits[res]}).")
                return False, reason

    # If neither of the above checks triggered a failure, the request is plausible enough
    # to pass to the full solver.
    return True, "Pre-check passed. Handing over to the MILP solver for a full feasibility check."

def log_pre_solve_details(r_rsch, op_code):
    """Logs a detailed snapshot of the rescheduling problem before solving."""
    req = r_rsch.request
    task_id = req.task
    desired_time = req.desired_time
    original_time = r_rsch.start.get(task_id, 'N/A')
    task_obj = r_rsch.tasks_dict.get(task_id)
    limits = r_rsch.predicates.get('limits', {})

    # --- Build the output string ---
    details = [
        "\n" + "="*20 + " Pre-Solve Details " + "="*20,
        f"  - Request Type: {req.rtype}",
        f"  - Operation Code: {op_code}",
        f"  - Task to Change: {task_id}",
        f"  - Time Change: From {original_time} -> To {desired_time}",
    ]

    # --- Explicitly state the resource needs of the target task ---
    req_task_usage = r_rsch.predicates.get('rsreqs', {}).get(task_id, {})
    if req_task_usage:
        usage_str = ", ".join([f"Res {r}: {a}" for r, a in sorted(req_task_usage.items())])
        details.append(f"  - Task {task_id} Resource Needs: {usage_str}")
    else:
        details.append(f"  - Task {task_id} Resource Needs: None")

    # --- Resource Change Details ---
    if req.rtype == "resource_req":
        res_id = req.required_resource
        new_amount = req.resource_amount
        original_amount = r_rsch.predicates.get('rsreqs', {}).get(task_id, {}).get(res_id, 'N/A')
        res_limit = limits.get(res_id, 'N/A')
        details.extend([
            f"  - Resource to Change: {res_id}",
            f"  - Resource Amount: From {original_amount} -> To {new_amount} (Limit: {res_limit})",
        ])

    # --- Precedence Details ---
    if task_obj:
        predecessors = sorted([p.tid for p in task_obj.pred])
        successors = sorted([s.tid for s in task_obj.succ])
        details.append(f"  - Predecessors: {predecessors if predecessors else 'None'}")
        details.append(f"  - Successors:   {successors if successors else 'None'}")

        related_tasks = set(predecessors) | set(successors)
        if related_tasks:
            related_starts = {t: r_rsch.start.get(t, 'N/A') for t in sorted(list(related_tasks))}
            details.append(f"  - Start Times of Related Tasks: {related_starts}")
    else:
        details.append("  - Precedence: Could not find task object.")

    # --- Resource Usage at Desired Timestep ---
    # Note: adjust_resource_margin has already been called, so this reflects the state *with* the moved task.
    details.append(f"  - Projected Usage at Timestep {desired_time}:")
    # Calculate usage from scratch for clarity and robustness, ignoring the potentially
    # confusing 'resource_margin' attribute from the Reschedule class.
    projected_usage, _ = calculate_projected_usage(r_rsch)
    relevant_usage = {r: u for r, u in projected_usage.items() if u > 0}
    if relevant_usage:
        for res, usage in sorted(relevant_usage.items()):
            details.append(f"    - Resource {res}: Used {usage} / Limit {limits.get(res, 'N/A')}")
    else:
        details.append("    - None")

    details.append("="*59 + "\n")
    print('\n'.join(details))

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Solve rescheduling problems based on recognized intents.")
    parser.add_argument("--instance", type=str, help="The specific instance ID to process (e.g., '407NUL').")
    parser.add_argument("--request", type=str, help="The specific request ID to process (e.g., 'req_000'). Requires --instance.")
    parser.add_argument("--intent_idx", type=int, help="The index of the intent to process for a given request. Requires --request.")
    args = parser.parse_args()

    if args.request and not args.instance:
        print("Error: --request requires --instance to be specified.")
        sys.exit(1)
    
    if args.intent_idx is not None and not args.request:
        print("Error: --intent_idx requires --request to be specified.")
        sys.exit(1)

    gencfg_file = f"./gencfg.json"

    gencfg = load_gencfg_once(gencfg_file)
    inst = load_instances_resche_milp(gencfg)

    ### solve rcpsp resche milp
    # Flags to check if the specified items were found and processed
    instance_processed = False
    request_processed = False
    intent_processed = False

    decision_trees = {
        "time_req": postpone_dt, \
        "resource_req": resource_change_dt,
        None: None
    }

    operations = {
        "time_req": {
            "op_00": op_code00_postpone_routine, \
            "op_01": op_code01_postpone_routine, \
            "op_10": op_code10_postpone_routine, \
            "op_11": op_code11_postpone_routine},
        "resource_req": {
            "op_00": op_code00_resource_routine, \
            "op_01": op_code01_resource_routine, \
            "op_10": op_code10_resource_routine, \
            "op_11": op_code11_resource_routine}
    }

    print("==== ==== ====")
    inst_id_dir = f"{gencfg['inst_dir']}/{gencfg['inst_id']}"
    idth = 0

    for id, ig_ids in gencfg['igs'].items():
        # If a specific instance is requested, skip all others
        if args.instance and id != args.instance:
            continue
        instance_processed = True

        for ig_id_key, ig_id in gencfg["igs"][id].items():
            if ig_id_key != "ig_id":
                continue

            base = f"{inst_id_dir}/{id}_{ig_id}"
            inst_file = f"{base}_inst.lp"
            aux_file = f"{base}_aux.lp"
            sol_file = f"{base}_sol_resch_milp.lp"
            init_sol_file = f"{base}_sol_asp.lp"
            intent_file = f"{base}_intent.json"
            reqs_file = f"{base}_reqs.json"
            evidence_file = f"{base}_evidence.json"
            sol_base = f"{base}_sol_resch_milp"

            _inst = load_file(inst_file)
            _aux = load_file(aux_file)

            preds  = parse_inst_predicates(_inst)
            preds = parse_aux_predicates(_aux, preds)
            _init_sol = load_file(init_sol_file)
            _preds = parse_initial_solution(_init_sol)
            preds["start"] = {st.tid: st.tstep for st in _preds["start"]}
            preds["total_dur"] = _preds["total_dur"]

            with open(reqs_file) as f:
                reqd = json.load(f)

            with open(intent_file) as f:
                intent_dict = json.load(f)

            evidence_dict = {}
            if os.path.exists(evidence_file):
                with open(evidence_file) as f:
                    evidence_dict = json.load(f)
            else:
                # print(f"Warning: Evidence file not found: {evidence_file}")
                pass

            for req_id, the_label in reqd["labels"].items():
                # If a specific request is requested, skip all others
                if args.request and req_id != args.request:
                    continue
                request_processed = True

                req_list = reqd["reqs"][req_id]
                #print(f"req_list:{req_list}")
                rtype = determine_req_type(req_list, preds)
                is_valid = check_if_valid_type(rtype, req_list, preds)
                if not is_valid:
                    # TODO: we have to write the invalid req to the sol.
                    print(f"invalid req:{req_id}, label:{the_label}")
                    continue

                request = Request(rtype)
                request.load_from_req_list(req_list)
                request.request_type = request.rtype # Add the expected attribute for reschedule.py

                print(f"==> intent_dict[{req_id}]:{intent_dict[req_id]}")
                for i, _intent in enumerate(intent_dict[req_id]):
                    # If a specific intent index is requested, skip others
                    if args.intent_idx is not None and i != args.intent_idx:
                        continue
                    intent_processed = True

                    op_code = decision_trees[rtype](_intent)
                    print(f"====> valid req:{req_id}, rtype:{rtype}, " + \
                          f"op_code:{op_code}")
                    # Describe what the recognized intent means in human-readable terms.
                    print(f"      {get_intent_description(_intent)}")

                    start_time = time.time()
                    try:
                        # Extract weather conditions
                        weather_conditions = "clear"
                        if req_id in evidence_dict:
                            weather_conditions = evidence_dict[req_id].get("initial_evidence", {}).get("context", {}).get("weather_conditions", "clear")

                        r_rsch = Resche(request, timeout=gencfg["timeout"], weather_conditions=weather_conditions)
                        r_rsch.predicates = parse_inst_predicates(_inst)
                        r_rsch.predicates = parse_aux_predicates(
                            _aux, r_rsch.predicates
                        )
                        r_rsch.setup_instance()
                        # r_rsch.set_objective() # Moved to setup_problem in reschedule.py to handle horizon extension
                        r_rsch.load_current_schedule(sol_file=init_sol_file)
                        r_rsch.adjust_resource_margin()

                        # Log a detailed summary before calling the solver
                        log_pre_solve_details(r_rsch, op_code)

                        # --- FIX: Apply resource change to the solver's internal model ---
                        if request.rtype == "resource_req":
                            task_to_change = request.task
                            res_to_change = request.required_resource
                            new_amount = request.resource_amount
                            
                            r_rsch.predicates['rsreqs'][task_to_change][res_to_change] = new_amount
                        # --- END FIX ---

                        # Pre-solver check for obvious infeasibility.
                        is_feasible, reason = check_pre_solve_feasibility(r_rsch, _intent)
                        result = None
                        if is_feasible:
                            # Only run the solver if the pre-check passes
                            result = operations[rtype][op_code](r_rsch)
                    
                    except Exception as e:
                        # Catch ANY crash (setup, pre-check, or solve)
                        import traceback
                        print(f"\nCRITICAL ERROR: Exception for {id}_{ig_id}_{req_id}_{i}")
                        print(f"Exception: {e}")
                        traceback.print_exc()
                        result = None
                        is_feasible = False
                        reason = f"Script Crashed: {e}"
                        
                    end_time = time.time()
                    elapsed_time = end_time - start_time

                    # Prepare solution dictionary to be saved
                    _sol = {}
                    
                    # Process result and print to screen
                    # Check for solution result robustness
                    if result and result.prob and result.prob.sol_status == LpStatusOptimal:
                        objective = value(result.prob.objective)
                        sol_time = result.prob.solutionTime
                        # This is the structure for the JSON file.
                        _sol = {"total_dur": objective, "time": sol_time, "status": "Optimal"}
                        
                        # LOGGING: Granular Success
                        print(f"[OK] {id}_{ig_id}_{req_id}_{i}: " + \
                              f"Makespan:{objective}, " + \
                              f"Time:{sol_time:06.3f}s")

                        # Write solution file and visualize
                        buff = f"% req_id:{req_id}_{i}, req_type:{rtype}\n"
                        buff += f"% task:{request.task}, "
                        buff += f"desired_time:{request.desired_time}\n"
                        buff += f"% req_resource:{request.required_resource}, "
                        buff += f"res_amount:{request.resource_amount}\n"
                        buff += f"% intent:{_intent}\n"
                        buff += result.convert_sol_to_asp_form()

                        # Add the precedence relations used for this solution to make the file self-contained
                        buff += f"\n%%%%% precedence relations used %%%%%\n"
                        current_psrels = result.predicates.get('psrels', [])

                        # Filter out auxiliary relations involving dummy tasks that were added for the solver.
                        # The visualization should only show relations between original tasks from the instance file.
                        # We re-parse the original instance file to get the set of "real" tasks.
                        original_preds_for_filtering = parse_inst_predicates(_inst)
                        original_tasks = set(original_preds_for_filtering.get('tasks', []))

                        for pred, succ in sorted(current_psrels):
                            if pred in original_tasks and succ in original_tasks:
                                buff += f"psrel({pred},{succ}).\n"

                        req_intent_sol_file = f"{sol_base}_{req_id}_{i:02d}.lp"
                        write_each_solution(buff, req_intent_sol_file)

                        visualize(inst_file, init_sol_file, r_rsch, req_intent_sol_file)
                        # Handle failure cases
                        # This is for display purposes only.
                        status_str = ""
                        reason_str = ""
                        display_sol_time = elapsed_time # Default to measured time

                        if not is_feasible:
                            status_str = "Pre-check Failed"
                            reason_str = reason
                        elif result: # Pre-check passed, but solver failed
                            # Use .get() to avoid KeyError for non-standard solver statuses like '2',
                            # which can occur if the solver times out or encounters other issues.
                            status_code = result.prob.sol_status
                            if status_code == 2: # Common for timeout in pulp
                                status_str = "Solver Timed Out"
                                reason_str = f"Solver exceeded time limit of {gencfg['timeout']} seconds."
                            else:
                                status_str = LpStatus.get(status_code, f"Unknown Solver Status ({status_code})")
                            
                            # If pulp reported a solutionTime, use it, otherwise use our measured time
                            if result.prob.solutionTime != -1.000:
                                display_sol_time = result.prob.solutionTime
                        else:
                            status_str = "Unknown Failure" # Should ideally not be reached if pre-check is robust
                            reason_str = "Solver was not invoked or returned no result."
                        
                        # This is the structure for the JSON file.
                        _sol = {"total_dur": -1, "time": -1, "status": status_str} # Keep -1 for recording purposes.

                        # Print detailed error for interactive debugging
                        print(f"\nError: Solver failed for {id}_{ig_id}_{req_id}_{i}")
                        print(f"  Status: {status_str}")
                        if reason_str:
                            print(f"  Reason: {reason_str}")
                        
                        # Also print the simple, parsable failure line for consistency
                        # Show the actual time taken for diagnosis, but record -1 in the final JSON.
                        print(f"{id}_{ig_id}_{req_id}_{i}: total_dur: -1, took:{display_sol_time:06.3f} sec.\n")

                    # Save the result (_sol) to the main instance dictionary
                    if f"{id}_{ig_id}" not in inst["igs"]:
                        inst["igs"][f"{id}_{ig_id}"] = {}
                    if f"{req_id}" not in inst["igs"][f"{id}_{ig_id}"]:
                        inst["igs"][f"{id}_{ig_id}"][f"{req_id}"] = {}
                    inst["igs"][f"{id}_{ig_id}"][f"{req_id}"][i] = _sol

                    idth += 1
                    if idth % 1 == 0:
                        # Granular progress update for user visibility
                        print(f"==== {idth:03d} / {len(gencfg['igs'].keys()):03d} (Active) ====")
                    # break # This processes only one intent per request.

                #sys.exit()
                # break # This was causing only one request per instance to be processed.
            print("--==00==--")
            # break # This was causing only one instance group to be processed.

            ## TODO: we have to declare each op_code functions.

            #r_rsch = Reschedule(request, timeout=gencfg["timeout"])
            #r_rsch.predicates = parse_inst_predicates(_inst)
            #r_rsch.predicates = parse_aux_predicates(_aux, r_rsch.predicates)
            #r_rsch.setup_instance()
            #r_rsch.set_objective()
            #r_rsch.load_current_schedule(sol_file=init_sol_file)
            #r_rsch.adjust_resource_margin()

        # This was causing only one instance to be processed.
        # break


    # --- Post-execution validation and error reporting ---
    if args.instance and not instance_processed:
        print(f"\nError: Instance '{args.instance}' not found in gencfg.json.")
        print(f"Available instances: {list(gencfg['igs'].keys())}")
        sys.exit(1)

    if args.request and not request_processed:
        print(f"\nError: Request '{args.request}' not found for instance '{args.instance}'.")
        # To be helpful, load the reqs file and list available requests
        ig_id = gencfg['igs'][args.instance]['ig_id']
        base = f"{inst_id_dir}/{args.instance}_{ig_id}"
        reqs_file = f"{base}_reqs.json"
        try:
            with open(reqs_file) as f:
                reqd = json.load(f)
            print(f"Available requests: {list(reqd['reqs'].keys())}")
        except FileNotFoundError:
            print(f"Could not open request file for error reporting: {reqs_file}")
        sys.exit(1)

    if args.intent_idx is not None and not intent_processed:
        print(f"\nError: Intent index '{args.intent_idx}' is invalid for request '{args.request}'.")
        ig_id = gencfg['igs'][args.instance]['ig_id']
        base = f"{inst_id_dir}/{args.instance}_{ig_id}"
        intent_file = f"{base}_intent.json"
        with open(intent_file) as f:
            intent_dict = json.load(f)
        num_intents = len(intent_dict.get(args.request, []))
        print(f"Valid indices for this request are from 0 to {num_intents - 1}.")
        sys.exit(1)

    write_solution(gencfg, inst)
