"""
This module provides functions to generate a new, random RCPSP instance set.
It is based on the logic from the original `hai_ext/generator` directory,
merging `instance.py` and `generator_plain.py`.
"""

import os
import errno
import sys
import json
import string
from random import randint, choice, sample
from pathlib import Path
from collections import defaultdict

# Use absolute imports based on the project root added to sys.path by entry-point scripts.
# Fixed import for local execution
sys.path.append(str(Path(__file__).resolve().parent.parent))
from solver.asp_form import (load_file, parse_inst_predicates,
                                               create_extra_stuff, create_aux_predicates)

# --- Globals used by generation functions ---
cfg = {}

def id_generator(size=8, chars=string.ascii_lowercase + string.digits):
    """Generates a random ID."""
    return ''.join(choice(chars) for _ in range(size))


class task:
    """Represents a task in the RCPSP problem."""
    def __init__(self, tid, dur, rdict):
        self.tid = tid
        self.dur = dur
        self.succ = set()
        self.pred = set()
        self.resources = rdict

    def __repr__(self):
        p = f"T({self.tid:04d}, "
        p += f"{self.dur:02d}, "
        p += f"{self.resources}, "
        p += f"pred:["
        for i, p_task in enumerate(list(self.pred)):
            if i == len(self.pred) - 1:
                p += f"{p_task.tid}"
            else:
                p += f"{p_task.tid}, "
        p += f"], "
        p += f"succ:["
        for i, s_task in enumerate(list(self.succ)):
            if i == len(self.succ) - 1:
                p += f"{s_task.tid}"
            else:
                p += f"{s_task.tid}, "
        p += f"])"
        return p

    def __iter__(self):
        return self

    def __hash__(self):
        return hash(self.tid)

    def __contains__(self, resource):
        return resource in self.resources

    def amount(self, resource):
        assert resource in self.resources
        return self.resources[resource]

    def rtypes(self):
        return set(self.resources.keys())


def get_duration():
    """Gets a random duration for a task based on global config."""
    global cfg
    return randint(1, cfg['duration_max'])


def get_resource_amount_pairs():
    """Gets a random set of resource requirements for a task."""
    global cfg
    resource_count = randint(1, cfg['resource_quarter'])
    rdict = {}
    while len(rdict) < resource_count:
        rtype = randint(0, cfg['resource_type_count'] - 1)
        ramount = randint(1, cfg['amount_quarter'])
        rdict[rtype] = ramount
    return rdict


def convert_to_asp_form(g):
    """Converts a graph of tasks into ASP format."""
    buf = f"%%%%%% Total {len(g)} tasks %%%%%%\n"
    for t in g.values():
        buf += f"task({t.tid}).\n"
    buf += f"\n"
    for t in g.values():
        buf += f"dur({t.tid}, {t.dur}).\n"
    buf += f"\n"
    for t in g.values():
        for pred in t.pred:
            buf += f"psrel({pred.tid}, {t.tid}).\n"
    buf += f"\n"
    resource_limits = {}
    for t in g.values():
        for res, req in t.resources.items():
            buf += f"rsreq({t.tid}, {res}, {req}).\n"
            if res not in resource_limits:
                resource_limits[res] = req
            else:
                resource_limits[res] = max(resource_limits[res], req)
    buf += f"\n"
    for res, limit in resource_limits.items():
        buf += f"limit({res}, {limit}).\n"
    buf += f"\n"
    return buf


def partition(total_count, low_bound, high_bound):
    """Partitions a total number of tasks into smaller groups (trees)."""
    low_count = total_count // low_bound
    high_count = total_count // high_bound
    sampled = []
    found = False
    while True:
        sampled = []
        # This loop is not guaranteed to terminate and can be inefficient.
        # A better approach would be to use a more direct partitioning algorithm.
        # However, sticking to original logic for now.
        for _ in range(high_count, low_count + 1):
            sampled.append(randint(low_bound, high_bound))
            if sum(sampled) == total_count:
                found = True
                break
            elif sum(sampled) > total_count:
                break
        if found:
            break

    cursor = 1
    parts = []
    for size_p in sampled:
        parts.append((cursor, cursor + size_p - 1))
        cursor += size_p
    return parts


def gen_tasks(cursor, count):
    """Generates a list of tasks."""
    task_list = []
    for i in range(cursor, cursor + count):
        dur = get_duration()
        rdict = get_resource_amount_pairs()
        task_list.append(task(i, dur, rdict))
    return task_list


def connect(t1, t2):
    """Creates a precedence relationship between two tasks."""
    t1.succ.add(t2)
    t2.pred.add(t1)

# --- Shape functions to generate different graph structures ---

def shape_2_1(cursor):
    (t1, t2) = gen_tasks(cursor, 2)
    connect(t1, t2)
    return [t1, t2]

def shape_3_1(cursor):
    (t1, t2, t3) = gen_tasks(cursor, 3)
    connect(t1, t3)
    connect(t2, t3)
    return [t1, t2, t3]

def shape_3_2(cursor):
    (t1, t2, t3) = gen_tasks(cursor, 3)
    connect(t1, t2)
    connect(t1, t3)
    return [t1, t2, t3]

def shape_3_3(cursor):
    (t1, t2, t3) = gen_tasks(cursor, 3)
    connect(t1, t2)
    connect(t2, t3)
    return [t1, t2, t3]

def shape_4_1(cursor):
    (t1, t2, t3, t4) = gen_tasks(cursor, 4)
    connect(t1, t3)
    connect(t2, t3)
    connect(t3, t4)
    return [t1, t2, t3, t4]

def shape_4_2(cursor):
    (t1, t2, t3, t4) = gen_tasks(cursor, 4)
    connect(t1, t2)
    connect(t2, t3)
    connect(t2, t4)
    return [t1, t2, t3, t4]

def shape_4_3(cursor):
    (t1, t2, t3, t4) = gen_tasks(cursor, 4)
    connect(t1, t2)
    connect(t1, t3)
    connect(t3, t4)
    return [t1, t2, t3, t4]

def shape_4_4(cursor):
    (t1, t2, t3, t4) = gen_tasks(cursor, 4)
    connect(t1, t2)
    connect(t2, t3)
    connect(t4, t3)
    return [t1, t2, t3, t4]

def shape_4_5(cursor):
    (t1, t2, t3, t4) = gen_tasks(cursor, 4)
    connect(t1, t2)
    connect(t2, t3)
    connect(t3, t4)
    return [t1, t2, t3, t4]

def shape_5_1(cursor):
    (t1, t2, t3, t4, t5) = gen_tasks(cursor, 5)
    connect(t1, t3)
    connect(t2, t3)
    connect(t3, t4)
    connect(t4, t5)
    return [t1, t2, t3, t4, t5]

def shape_5_2(cursor):
    (t1, t2, t3, t4, t5) = gen_tasks(cursor, 5)
    connect(t1, t2)
    connect(t2, t3)
    connect(t3, t4)
    connect(t3, t5)
    return [t1, t2, t3, t4, t5]

def shape_5_3(cursor):
    (t1, t2, t3, t4, t5) = gen_tasks(cursor, 5)
    connect(t1, t2)
    connect(t1, t3)
    connect(t3, t4)
    connect(t4, t5)
    return [t1, t2, t3, t4, t5]

def shape_5_4(cursor):
    (t1, t2, t3, t4, t5) = gen_tasks(cursor, 5)
    connect(t1, t2)
    connect(t2, t3)
    connect(t3, t4)
    connect(t5, t4)
    return [t1, t2, t3, t4, t5]

def shape_5_5(cursor):
    (t1, t2, t3, t4, t5) = gen_tasks(cursor, 5)
    connect(t1, t2)
    connect(t2, t3)
    connect(t2, t4)
    connect(t3, t5)
    return [t1, t2, t3, t4, t5]

def shape_5_6(cursor):
    (t1, t2, t3, t4, t5) = gen_tasks(cursor, 5)
    connect(t1, t2)
    connect(t2, t3)
    connect(t4, t3)
    connect(t3, t5)
    return [t1, t2, t3, t4, t5]

def shape_5_7(cursor):
    (t1, t2, t3, t4, t5) = gen_tasks(cursor, 5)
    connect(t1, t2)
    connect(t2, t3)
    connect(t3, t4)
    connect(t4, t5)
    return [t1, t2, t3, t4, t5]

_var = {2: 1, 3: 3, 4: 5, 5: 7}
shapes = {
    2: {1: shape_2_1},
    3: {1: shape_3_1, 2: shape_3_2, 3: shape_3_3},
    4: {1: shape_4_1, 2: shape_4_2, 3: shape_4_3, 4: shape_4_4, 5: shape_4_5},
    5: {1: shape_5_1, 2: shape_5_2, 3: shape_5_3, 4: shape_5_4, 5: shape_5_5,
        6: shape_5_6, 7: shape_5_7}
}

def generate_subprojects(cfg_param, ids=False):
    """Generates a set of subprojects (a forest of task trees)."""
    global cfg, _var, shapes
    cfg = cfg_param  # Set global cfg for helper functions

    total_count = cfg['task_max_count']
    low_bound = cfg['low_bound']
    high_bound = cfg['high_bound']

    parts = partition(total_count, low_bound, high_bound)
    tasks, cursor, idx, tree_dict = [], 1, 1, {}
    for (lob, highb) in parts:
        t_type = highb - lob + 1
        t_shape = 1 if t_type == 2 else randint(1, _var[t_type])
        _tree = shapes[t_type][t_shape](cursor)
        tasks += _tree
        tree_dict[idx] = _tree
        cursor = highb + 1
        idx += 1

    task_dict = {t.tid: t for t in tasks}
    if ids:
        return (task_dict, tree_dict)
    else:
        return task_dict


def calculate_eis_lis(preds):
    """
    Calculates EIS and LIS based on critical path method, without requiring
    a pre-calculated horizon. This implementation is based on the standard
    project management algorithm and inspired by the original `preprocess.py`.
    """
    # The tasks from parse_inst_predicates is a list. create_extra_stuff
    # adds dummy tasks 0 and N+1 to durs and psrels, but not to the tasks list.
    # We reconstruct the full task set from the durations dictionary, which is correct.
    tasks = set(preds["durs"].keys())
    durs = preds["durs"]
    # Ensure psrels are hashable tuples in a set for efficiency
    precs = set(tuple(p) for p in preds["psrels"])

    successors = defaultdict(list)
    predecessors = defaultdict(list)
    for u, v in precs:
        if u not in tasks or v not in tasks:
            continue # Skip psrels involving tasks not in the main set
        successors[u].append(v)
        predecessors[v].append(u)

    # Topological sort to process tasks in order
    in_degree = {t: 0 for t in tasks}
    for u, v in precs:
        if u in in_degree and v in in_degree:
            in_degree[v] += 1

    # Start with nodes that have no predecessors (e.g., the dummy source task 0)
    queue = [t for t in tasks if in_degree.get(t, 0) == 0]
    sorted_tasks = []
    while queue:
        u = queue.pop(0)
        sorted_tasks.append(u)
        for v in successors.get(u, []):
            in_degree[v] -= 1
            if in_degree[v] == 0:
                queue.append(v)

    if len(sorted_tasks) != len(tasks):
        print("Warning: Cycle detected in task graph or orphan tasks exist. "
              "Falling back to sorting by task ID.")
        sorted_tasks = sorted(list(tasks))

    # --- Calculate EIS (Earliest Start Time) ---
    eis = {t: 0 for t in tasks}
    for task_id in sorted_tasks:
        if predecessors[task_id]:
            eis[task_id] = max(eis.get(p, 0) + durs.get(p, 0) for p in predecessors[task_id])

    # --- Calculate LIS (Latest Start Time) ---
    # The project makespan is the EIS of the final sink node plus its duration.
    # Since the dummy sink has duration 0, it's just its EIS.
    sink_nodes = [t for t in tasks if not successors.get(t)]
    if not sink_nodes:
        # This case shouldn't happen with create_extra_stuff, but as a fallback:
        makespan = max(eis.get(t, 0) + durs.get(t, 0) for t in tasks)
    else:
        # The makespan is the maximum of the earliest finish times of all sink nodes.
        makespan = max(eis.get(t, 0) + durs.get(t, 0) for t in sink_nodes)

    lis = {t: makespan for t in tasks}
    for task_id in reversed(sorted_tasks):
        if not successors.get(task_id): # It's a sink node
             lis[task_id] = makespan - durs[task_id]
        else:
            lis[task_id] = min(lis.get(s, makespan) - durs[task_id] for s in successors[task_id])

    preds["eis"] = eis
    preds["lis"] = lis
    return preds


def create_dir(dir_name):
    """Creates a directory if it doesn't exist."""
    Path(dir_name).mkdir(parents=True, exist_ok=True)


def get_default_gencfg():
    """Returns a default configuration dictionary for instance generation."""
    return {
        "duration_max": 5,
        "task_max_count": 20,
        "resource_type_count": 4,
        "resource_quarter": 2,
        "amount_quarter": 5,
        "low_bound": 2,
        "high_bound": 5,
        "inst_count_max": 1,
        "igs": {},
        "ids": [],
        "num_of_insts": 5,
        "inst_id": "000000",
        "inst_dir": "instances",
        "timeout": 600,
    }


def run_instance_generation(num_of_insts_to_add=None, existing_config_path=None):
    """
    Main execution function for generating a new instance set.
    Can also be used to add instances to an existing set.
    """
    inst_dir = Path("instances")
    create_dir(inst_dir)

    inst_list_file = inst_dir / "inst_list.json"
    try:
        with open(inst_list_file) as f:
            inst_list = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        inst_list = {}

    if existing_config_path:
        # --- ADD MODE ---
        print("  Mode: Adding to existing instance set.")
        gencfg_file = Path(existing_config_path)
        with open(gencfg_file) as f:
            gencfg = json.load(f)
        
        num_to_generate = num_of_insts_to_add if num_of_insts_to_add is not None else 1
        new_inst_id = gencfg['inst_id'] # Use existing instance set ID
        
        new_ids = []
        for _ in range(num_to_generate):
            while True:
                new_id = id_generator(size=6, chars=string.ascii_uppercase + string.digits)
                if new_id not in gencfg.get('ids', []) and new_id not in gencfg.get('igs', {}):
                    new_ids.append(new_id)
                    break
        
        ids_to_process = new_ids
        print(f"  Generating {len(ids_to_process)} new instance(s): {ids_to_process}")

    else:
        # --- BOOTSTRAP MODE ---
        print("  Mode: Bootstrapping new instance set.")
        while True:
            new_inst_id = id_generator()
            if new_inst_id not in inst_list:
                break
        
        gencfg_file = Path("gencfg.json")
        # Try to load existing config to preserve settings like timeout,
        # num_of_insts, etc. Otherwise, get a default config.
        if gencfg_file.exists():
            with open(gencfg_file) as f:
                gencfg = json.load(f)
            # Clear out old instance data for regeneration
            gencfg['igs'] = {}
            gencfg['ids'] = []
        else:
            gencfg = get_default_gencfg()

        gencfg['inst_id'] = new_inst_id
        
        num_to_generate = gencfg['num_of_insts']
        
        new_ids = []
        for _ in range(num_to_generate):
            while True:
                new_id = id_generator(size=6, chars=string.ascii_uppercase + string.digits)
                if new_id not in new_ids:
                    new_ids.append(new_id)
                    break
        ids_to_process = new_ids
        print(f"  Generating {len(ids_to_process)} new instance(s): {ids_to_process}")

    new_inst_id_dir = inst_dir / new_inst_id
    create_dir(new_inst_id_dir)

    # This loop processes only the new IDs
    newly_generated_igs = {}
    for i, inst_id_prefix in enumerate(ids_to_process):
        print(f"--- Generating instance {inst_id_prefix} ---")
        ig = generate_subprojects(gencfg)
        _inst_content = convert_to_asp_form(ig)

        ig_id = f'ig{0:0{2 + gencfg["inst_count_max"] // 16}x}'
        
        # Store the generated instance info
        newly_generated_igs[inst_id_prefix] = {'ig_id': ig_id}

        base_path = new_inst_id_dir / f"{inst_id_prefix}_{ig_id}"
        inst_file = base_path.with_name(f"{base_path.name}_inst.lp")
        aux_file = base_path.with_name(f"{base_path.name}_aux.lp")

        with open(inst_file, 'w') as f:
            f.write(_inst_content)

        preds = parse_inst_predicates(_inst_content)
        preds = create_extra_stuff(preds)
        preds = calculate_eis_lis(preds)
        _aux_content = create_aux_predicates(preds)

        with open(aux_file, 'w') as f:
            f.write(_aux_content)

        print(f"  Instance '{base_path.name}' with {len(ig)} tasks written.")

    # Update the main gencfg object
    gencfg.setdefault('igs', {}).update(newly_generated_igs)
    gencfg.setdefault('ids', []).extend(ids_to_process)
    gencfg['num_of_insts'] = len(gencfg['ids'])

    # Update inst_list.json only in bootstrap mode
    if not existing_config_path:
        inst_list[new_inst_id] = (gencfg['num_of_insts'], gencfg['task_max_count'])
        with open(inst_list_file, 'w') as f:
            json.dump(inst_list, f, indent=4)
        print(f"Updated instance list in '{inst_list_file}'")

    # Write the final gencfg.json
    with open(gencfg_file, 'w') as f:
        json.dump(gencfg, f, indent=4, sort_keys=True)
    print(f"\nUpdated '{gencfg_file}' with new instance data.")

    return gencfg


if __name__ == "__main__":
    run_instance_generation()
