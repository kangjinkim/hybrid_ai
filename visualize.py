from pathlib import Path
import sys
import re

# Add solver path to allow importing asp_form
solver_path = Path(__file__).resolve().parent.parent / 'solver'
sys.path.insert(0, str(solver_path))

#from asp_form import load_file, parse_inst_predicates, parse_initial_solution
# from asp_form import load_file, parse_inst_predicates, parse_initial_solution
from solver.asp_form import load_file, parse_inst_predicates, parse_initial_solution
from plot_schedule import plot_schedule_comparison

def parse_psrels_from_solution(solution_content):
    """Parses psrel facts from a solution file's string content."""
    psrel_pattern = re.compile(r'psrel\((\d+),\s*(\d+)\)')
    psrels = [
        (int(match.group(1)), int(match.group(2)))
        for match in psrel_pattern.finditer(solution_content)
    ]
    return psrels

def parse_schedule(sol_file_path, preds):
    """Parses a solution file and combines it with instance predicates."""
    if not sol_file_path.exists():
        print(f"Warning: Solution file not found for visualization: {sol_file_path}")
        return None

    sol_content = load_file(sol_file_path)
    sol_preds = parse_initial_solution(sol_content)

    schedule = {
        'starts': {st.tid: st.tstep for st in sol_preds.get("start", [])},
        'durs': preds['durs'],
        'rsreqs': preds['rsreqs'],
        # Parse the precedence relations from the solution file itself.
        'psrels': parse_psrels_from_solution(sol_content)
    }
    return schedule

def visualize(inst_file, init_sol_file, r_rsch, req_intent_sol_file):
    """
    Orchestrates the visualization of original and rescheduled plans.

    Args:
        inst_file (str): Path to the instance file (_inst.lp).
        init_sol_file (str): Path to the initial solution file (_sol_asp.lp).
        r_rsch (Reschedule): The Reschedule object containing request info.
        req_intent_sol_file (str): Path to the new solution file for this request.
    """
    inst_file_path = Path(inst_file)
    init_sol_file_path = Path(init_sol_file)
    req_intent_sol_file_path = Path(req_intent_sol_file)

    # 1. Load base instance data
    inst_content = load_file(inst_file_path)
    original_preds = parse_inst_predicates(inst_content)

    # 2. Parse original schedule
    original_schedule = parse_schedule(init_sol_file_path, original_preds)
    if not original_schedule: return
    original_schedule['name'] = 'Original'
    # The original solution file (_sol_asp.lp) does not contain psrel facts.
    # We must get them from the main instance predicates.
    original_schedule['psrels'] = original_preds.get('psrels', [])

    # 3. Parse rescheduled plan
    # For the new schedule, we must use the predicates from the Reschedule object,
    # as they may have been modified (e.g., for a resource request). This ensures
    # the visualization correctly reflects the change.
    new_schedule = parse_schedule(req_intent_sol_file_path, r_rsch.predicates)
    if not new_schedule: return
    new_schedule['name'] = 'Rescheduled'
    # For the rescheduled plan, the psrels are correctly parsed from its own
    # solution file, which now includes them.

    # 4. Prepare for plotting
    req = r_rsch.request
    title = f"Reschedule Comparison for Request: Task {req.task} to time {req.desired_time}"
    output_file = req_intent_sol_file_path.with_suffix('.png')

    # 5. Plot using the new detailed comparison function
    plot_schedule_comparison(
        schedules=[original_schedule, new_schedule], 
        preds=r_rsch.predicates, # Use the (potentially modified) predicates for limits
        request=req, 
        title=title, 
        output_file=output_file
    )