import sys
from pathlib import Path
import json
import logging
from pulp import value, LpStatusOptimal
import time

# Paths
sys.path.append(str(Path(__file__).resolve().parent))
sys.path.append(str(Path(__file__).resolve().parent.parent))

# Fix for missing 'instance' module
from generation import generate_instance
sys.modules['instance'] = generate_instance

from solver.asp_form import load_file, parse_inst_predicates, parse_aux_predicates
from solver.reschedule import Reschedule
from request import Request
from plot_schedule import plot_schedule_comparison

class MockRequest:
    def __init__(self, task, rtype, target_value=None, required_resource=None):
        self.task = task
        self.rtype = rtype
        self.target_value = target_value
        self.required_resource = required_resource

def setup_reschedule_obj(req_list, preds, aux_path, init_sol_path):
    if len(req_list) == 2:
         rtype = "time_req"
    elif len(req_list) == 4:
         rtype = "resource_req"
    else:
         return None, None

    request = Request(rtype)
    request.load_from_req_list(req_list)
    request.request_type = rtype

    r_rsch = Reschedule(request, timeout=60)
    r_rsch.predicates = preds.copy()
    _aux = load_file(aux_path)
    r_rsch.predicates = parse_aux_predicates(_aux, r_rsch.predicates)
    
    r_rsch.setup_instance()
    r_rsch.set_objective()
    r_rsch.load_current_schedule(sol_file=init_sol_path)
    r_rsch.adjust_resource_margin()

    if rtype == "resource_req":
        task_to_change = request.task
        res_to_change = request.required_resource
        new_amount = request.resource_amount
        r_rsch.predicates['rsreqs'][task_to_change][res_to_change] = new_amount

    return r_rsch, rtype

def run_solver_logic(r_rsch, op_code):
    # op_code format: op_XY
    is_optimal = (op_code[3] == '1')
    is_dependent = (op_code[4] == '1')
    
    task = r_rsch.request.task
    timestep = r_rsch.request.desired_time
    
    if not is_dependent:
         r_rsch.unlink_precedence_relation()
    
    r_rsch.setup_problem()
    
    if not is_optimal:
        # Respectful Mode logic
        resp1 = r_rsch.gather_respected_tasks()
        dep1, resp2 = r_rsch.classify_dependents()
        resp3, dep3 = r_rsch.gather_respected_after(resp1 | resp2, dep1)
        for ti in resp3 - set([task]):
            r_rsch.prob += r_rsch.x[(ti, r_rsch.start[ti])] == 1
    
    r_rsch.prob += r_rsch.x[(task, timestep)] == 1
    
    r_rsch.solve()
    return r_rsch

def extract_schedule_data(solver, name):
    starts = {}
    # solver.x is LpVariable dict (j, t)
    # solver.J, solver.T
    for j in solver.J:
        for t in solver.T:
             if (j, t) in solver.x and value(solver.x[(j, t)]) == 1.0:
                 starts[j] = t
                 break
    
    return {
        'starts': starts,
        'durs': solver.predicates['durs'],
        'rsreqs': solver.predicates['rsreqs'],
        'name': name
    }

def run_visualization():
    inst_name = "2RSRVS_ig00"
    req_id = "req_000"
    base_dir = Path("instances")
    inst_files = list(base_dir.rglob(f"{inst_name}_inst.lp"))
    if not inst_files: return
    inst_file = inst_files[0]
    base_path = inst_file.parent
    
    reqs_file = base_path / f"{inst_name}_reqs.json"
    aux_file = base_path / f"{inst_name}_aux.lp"
    init_sol_file = base_path / f"{inst_name}_sol_asp.lp"
    
    print(f"Using instance: {inst_file}")
    
    _inst = load_file(inst_file)
    preds = parse_inst_predicates(_inst)
    
    reqs_data = json.load(open(reqs_file))
    req_params = reqs_data['reqs'][req_id]
    
    # Mock Request for Plotter (just for highlight)
    rtype = 'time_req' # req_000 is time_change in generated file
    r_task = req_params[0]
    mock_req = MockRequest(r_task, rtype)
    
    # 1. Baseline
    print("Running Baseline (op_10)...")
    r_rsch_base, _ = setup_reschedule_obj(req_params, preds, aux_file, init_sol_file)
    run_solver_logic(r_rsch_base, "op_10")
    sched_base = extract_schedule_data(r_rsch_base, "Baseline (Local Repair)")
    
    # 2. Proposed
    print("Running Proposed (op_01)...")
    r_rsch_prop, _ = setup_reschedule_obj(req_params, preds, aux_file, init_sol_file)
    run_solver_logic(r_rsch_prop, "op_01")
    sched_prop = extract_schedule_data(r_rsch_prop, "Proposed (Global Opt)")
    
    # 3. Plot
    output_png = f"schedule_comparison_{inst_name}_{req_id}.png"
    plot_schedule_comparison(
        [sched_base, sched_prop],
        preds,
        mock_req,
        f"Schedule Comparison: {inst_name} ({req_id})",
        output_file=output_png
    )

if __name__ == "__main__":
    run_visualization()
