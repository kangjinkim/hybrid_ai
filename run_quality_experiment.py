import json
import os
import sys
import time
import csv
import logging
from pathlib import Path
from collections import defaultdict
from pulp import LpStatusOptimal, value

# Setup paths
project_root = Path(__file__).resolve().parent
sys.path.insert(0, str(project_root))

from solver.asp_form import load_file, parse_inst_predicates, parse_aux_predicates, parse_initial_solution

# Fix for missing 'instance' module expected by solver.reschedule
from generation import generate_instance
sys.modules['instance'] = generate_instance

from solver.reschedule import Reschedule as Resche
from request import Request
from decision_rules import postpone_dt, resource_change_dt

# Setup basic logging
logging.basicConfig(level=logging.INFO, format='%(message)s')
logger = logging.getLogger("QUALITY_EXP")

class QualityExperiment:
    def __init__(self, gencfg_path="gencfg.json"):
        with open(gencfg_path) as f:
            self.gencfg = json.load(f)
        
        # Op-Code Mappings for Proposed Intent
        self.decision_trees = {
            "time_req": postpone_dt,
            "resource_req": resource_change_dt
        }
        
        # Op-Codes to function logic mapping (conceptually)
        # We will reuse the logic from solve_reschedule_milp.py manually here
        # to ensure we capture the return values cleanly.
        
    def get_op_code(self, intent_spec):
        # intent_spec is [is_optimal, is_dependent]
        # Logic: op_XY where X=Dependent (1=True), Y=Optimal (1=True)
        # Based on solve_reschedule_milp.py function definitions:
        # op_00: Indep, Respect
        # op_01: Indep, Optimal
        # op_10: Dep, Respect
        # op_11: Dep, Optimal
        
        is_optimal, is_dependent = intent_spec
        code = "op_" + ("1" if is_dependent else "0") + ("1" if is_optimal else "0")
        return code

    def setup_reschedule_obj(self, req_list, preds, inst_path, aux_path, init_sol_path):
        """Creates and sets up a Resche object."""
        # Determine request type
        # Simplification: we already know it from generating requests, but logic here:
        if len(req_list) == 2:
             rtype = "time_req"
        elif len(req_list) == 4:
             rtype = "resource_req"
        else:
             return None, None

        request = Request(rtype)
        request.load_from_req_list(req_list)
        request.request_type = rtype

        r_rsch = Resche(request, timeout=self.gencfg["timeout"])
        r_rsch.predicates = preds.copy() # Use parsed preds
        # Parse aux to add to preds
        _aux = load_file(aux_path)
        r_rsch.predicates = parse_aux_predicates(_aux, r_rsch.predicates)
        
        r_rsch.setup_instance()
        r_rsch.set_objective()
        r_rsch.load_current_schedule(sol_file=init_sol_path)
        r_rsch.adjust_resource_margin()

        # Update resource requirement if applicable
        if rtype == "resource_req":
            task_to_change = request.task
            res_to_change = request.required_resource
            new_amount = request.resource_amount
            r_rsch.predicates['rsreqs'][task_to_change][res_to_change] = new_amount

        return r_rsch, rtype

    def run_solver(self, r_rsch, op_code, rtype):
        """Runs the solver for a specific op_code."""
        # op_code format: op_XY where X=Optimal?, Y=Dependent?
        is_optimal = (op_code[3] == '1')
        is_dependent = (op_code[4] == '1')
        
        # Pre-check (Simplified from solve_reschedule_milp.py)
        # We assume clean state.
        
        # Configure solver based on op_code
        task = r_rsch.request.task
        timestep = r_rsch.request.desired_time
        
        if not is_dependent:
             r_rsch.unlink_precedence_relation()
        
        r_rsch.setup_problem()
        
        if not is_optimal:
            # Respectful Mode
            resp1 = r_rsch.gather_respected_tasks()
            dep1, resp2 = r_rsch.classify_dependents()
            resp3, dep3 = r_rsch.gather_respected_after(resp1 | resp2, dep1)
            for ti in resp3 - set([task]):
                r_rsch.prob += r_rsch.x[(ti, r_rsch.start[ti])] == 1
        
        # Enforce the requested change
        r_rsch.prob += r_rsch.x[(task, timestep)] == 1
        
        # Solve
        # Suppress solver output
        start_time = time.time()
        r_rsch.solve() 
        solve_time = time.time() - start_time
        
        makespan = -1
        if r_rsch.prob.sol_status == LpStatusOptimal:
            makespan = value(r_rsch.prob.objective)
            if r_rsch.prob.solutionTime != -1.000:
                solve_time = r_rsch.prob.solutionTime
        
        return makespan, solve_time

    def run_experiment(self, limit_per_instance=10):
        output_file = "quality_experiment_results.csv"
        fieldnames = ["instance_id", "request_id", "req_type", "proposed_op_code", "proposed_makespan", "proposed_time", "baseline_op_code", "baseline_makespan", "baseline_time"]
        
        count = 0
        with open(output_file, 'w', newline='') as csvfile:
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()
            
            # Legacy: specific inst_id_dir
            # inst_id_dir = Path(self.gencfg['inst_dir']) / self.gencfg['inst_id']
            
            # New approach: Scan ALL subdirectories in instances dir
            base_inst_dir = Path(self.gencfg['inst_dir'])
            
            # Gather all req files
            all_req_files = sorted(list(base_inst_dir.rglob("*_reqs.json")))
            logger.info(f"Found {len(all_req_files)} request files in {base_inst_dir}")

            for reqs_file in all_req_files:
                # reqs_file is like .../XXXXXX_ig00_reqs.json
                # base_name is XXXXXX_ig00
                base_name = reqs_file.name.replace("_reqs.json", "")
                base_path = reqs_file.parent / base_name
                
                # intent_file = base_path.with_name(f"{base_name}_intent.json")
                # But we can just construct it
                intent_file = reqs_file.with_name(f"{base_name}_intent.json")
                inst_file = reqs_file.with_name(f"{base_name}_inst.lp")
                aux_file = reqs_file.with_name(f"{base_name}_aux.lp")
                init_sol_file = reqs_file.with_name(f"{base_name}_sol_asp.lp")
                
                if not (reqs_file.exists() and intent_file.exists()):
                    continue
                
                logger.info(f"Processing instance {base_name}...")
                
                # Pre-load constraints optimization
                try:
                    _inst = load_file(inst_file)
                    base_preds = parse_inst_predicates(_inst)
                except Exception as e:
                    logger.error(f"Failed to load instance {base_name}: {e}")
                    continue
                
                reqs_data = json.load(open(reqs_file))
                intent_data = json.load(open(intent_file))
                
                req_count_local = 0 # reset for each instance
                for req_id, req_list in reqs_data['reqs'].items():
                    if req_count_local >= limit_per_instance: break
                    
                    if req_id not in intent_data: continue
                    
                    try:
                        # PROPOSED STRATEGY
                        # Get ground truth intent -> op_code
                        intent_spec = intent_data[req_id][0] # [is_optimal, is_dependent]
                        prop_op_code = self.get_op_code(intent_spec)
                        
                        # Setup and Run Proposed
                        r_rsch, rtype = self.setup_reschedule_obj(req_list, base_preds, inst_file, aux_file, init_sol_file)
                        prop_makespan, prop_time = self.run_solver(r_rsch, prop_op_code, rtype)
                        
                        # BASELINE STRATEGY
                        # Policy: "Safe" -> Respect Precedence, Local Impact (op_10)
                        base_op_code = "op_10"
                        
                        # Only run baseline if it's different from proposed (optimization)
                        # No, strict comparison requires measuring both independently to be safe
                        r_rsch_base, _ = self.setup_reschedule_obj(req_list, base_preds, inst_file, aux_file, init_sol_file)
                        base_makespan, base_time = self.run_solver(r_rsch_base, base_op_code, rtype)
                        
                        logger.info(f"  Req {req_id}: Prop({prop_op_code})={prop_makespan}, Base({base_op_code})={base_makespan}")
                        
                        writer.writerow({
                            "instance_id": base_name,
                            "request_id": req_id,
                            "req_type": rtype,
                            "proposed_op_code": prop_op_code,
                            "proposed_makespan": prop_makespan,
                            "proposed_time": prop_time,
                            "baseline_op_code": base_op_code,
                            "baseline_makespan": base_makespan,
                            "baseline_time": base_time
                        })
                        csvfile.flush()
                        req_count_local += 1
                        count += 1
                    except Exception as e:
                        logger.error(f"Error processing {req_id} in {base_name}: {e}")
                        continue

        logger.info(f"Experiment complete. Processed {count} requests.")

if __name__ == "__main__":
    exp = QualityExperiment()
    exp.run_experiment()
