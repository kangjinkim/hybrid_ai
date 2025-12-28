import json
from pathlib import Path
import sys
import logging

# Setup paths (robustly)
project_root = Path(__file__).resolve().parent.parent
sys.path.append(str(project_root))

from solver.asp_form import load_file, parse_inst_predicates, create_extra_stuff
from solver.rcpsp import RCPSP

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("INIT_SOLVER")

def run_initial_solutions():
    try:
        with open("gencfg.json") as f:
            gencfg = json.load(f)
    except FileNotFoundError:
        logger.error("gencfg.json not found.")
        return

    inst_id_dir = Path(gencfg['inst_dir']) / gencfg['inst_id']
    
    for inst_prefix, ig_info in gencfg['igs'].items():
        ig_id = ig_info['ig_id']
        base_name = f"{inst_prefix}_{ig_id}"
        base_path = inst_id_dir / base_name
        
        inst_file = base_path.with_name(f"{base_name}_inst.lp")
        sol_file = base_path.with_name(f"{base_name}_sol_asp.lp")
        
        if sol_file.exists():
            continue # Skip if already exists
            
        logger.info(f"Solving initial schedule for {base_name}...")
        
        if not inst_file.exists():
            logger.warning(f"Instance file missing: {inst_file}")
            continue

        # Load instance
        _inst = load_file(inst_file)
        preds = parse_inst_predicates(_inst)
        preds = create_extra_stuff(preds) # Ensure dummy tasks are there if needed by code
        
        # Setup Solver
        # Note: RCPSP class uses self.predicates
        rcpsp = RCPSP(timeout=gencfg.get('timeout', 600))
        rcpsp.predicates = preds
        
        rcpsp.setup_instance()
        rcpsp.set_objective()
        rcpsp.set_constraints()
        
        rcpsp.solve()
        
        if rcpsp.status == 1: # Optimal
             logger.info(f"  Solved. Makespan: {rcpsp.prob.objective.value()}")
             content = rcpsp.convert_sol_to_asp_form()
             with open(sol_file, 'w') as f:
                 f.write(content)
        else:
             logger.warning(f"  Failed to solve (Status {rcpsp.status})")

if __name__ == "__main__":
    run_initial_solutions()
