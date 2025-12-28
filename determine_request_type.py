import json
import os.path
import os
import sys
import string
import random

# Use absolute imports from the project root, which is set up by the entry-point scripts.
# This avoids fragile relative path manipulations.
from solver.asp_form import load_file
from solver.asp_form import parse_inst_predicates
from solver.asp_form import parse_aux_predicates
from solver.asp_form import parse_initial_solution

def determine_req_type(req, preds):
    if len(req) == 2:
        rtype = "time_req"
    elif len(req) == 4:
        rtype = "resource_req"
    else:
        rtype = None
    return rtype

def check_if_valid_type(rtype, req, preds):
    if rtype == "time_req":
        [A, B] = req
        if A not in preds["rsreqs"]:
            return False
        if B < 0 or B >= 2 * preds["total_dur"]:
            return False
        return True
    elif rtype == "resource_req":
        [A, B, C, D] = req
        if A not in preds["rsreqs"]:
            return False
        if B < 0 or B >= 2 * preds["total_dur"]:
            return False
        if C not in preds["rsreqs"][A]:
            return False
        if D < 0 or D > preds["limits"][C]:
            return False
        return True
    else:
        return False

if __name__ == "__main__":
    inst_dir = "./instances"
    gencfg_file = "./gencfg.json"

    if not os.path.exists(inst_dir):
        raise FileNotFoundError(f"Directory {inst_dir} doesn't exist!")

    if not os.path.exists(gencfg_file):
        raise FileNotFoundError(f"File {gencfg_file} doesn't exist!")

    with open(f"{inst_dir}/inst_list.json") as f:
        _inst_list = json.load(f)
    inst_list = {key: value for key, value in _inst_list.items()}

    with open(gencfg_file) as f:
        _gencfg = json.load(f)
    gencfg = {key: value for key, value in _gencfg.items()}

    #for id, ig_ids in gencfg['igs'].items():
    #    print(f"=> id:{id}, ig_ids:{ig_ids}")

    for id, ig_ids in gencfg['igs'].items():
        base = f"{inst_dir}/{gencfg['inst_id']}/{id}_{ig_ids['ig_id']}"
        inst_file = f"{base}_inst.lp"
        aux_file = f"{base}_aux.lp"
        sol_file = f"{base}_sol_asp.lp"
        reqs_file = f"{base}_reqs.json"
        intent_file = f"{base}_intent.json"

        _inst = load_file(inst_file)
        preds = parse_inst_predicates(_inst)

        _aux = load_file(aux_file)
        preds = parse_aux_predicates(_aux, preds)

        _sol = load_file(sol_file)
        _preds = parse_initial_solution(_sol)
        preds["start"] = {start.tid: start.tstep for start in _preds["start"]}
        preds["total_dur"] = _preds["total_dur"]

        with open(reqs_file) as f:
            reqd = json.load(f)

        with open(intent_file) as f:
            intent_dict = json.load(f)

        for req_id, the_label in reqd["labels"].items():
            req_list = reqd["reqs"][req_id]
            #rtype = determine_req_type(req_list, preds)
            rtype = determine_req_type(req_list)
            is_valid = check_if_valid_type(rtype, req_list, preds)
            print(f"  => rtype:{rtype}, is_valid:{is_valid}, " +
                  f"label:{the_label}")

            if is_valid:
                for i, _intent in enumerate(intent_dict[req_id]):
                    print(f"    => {i}: _intent:{_intent}")

        print("---- ---- ----")
