from clingo import Control, Function, String, Number
import re
from collections import namedtuple, defaultdict

# Define named tuples for the predicates we expect to parse from the decision tree ASP
Contradiction = namedtuple("Contradiction", ["sid"])
Query = namedtuple("Query", ["sid"])
Intent = namedtuple("Intent", ["op_code"])
Sym = namedtuple("Sym", ["sid", "value"])
Unknown = namedtuple("Unknown", ["sid"])

# Map predicate names to their respective parsers/named tuples
PREDICATE_MAP = {
    "contradiction": Contradiction,
    "query": Query,
    "intent": Intent,
    "sym": Sym,
    "unknown": Unknown,
}

def parse(model_string):
    """
    Parses a string representation of a clingo model into a dictionary of predicates.
    This function is specifically designed to handle the output of the decision tree ASP.
    Example input: "intent(op_01) query(2) ..."
    """
    predicates = defaultdict(list)
    # Regex to find atoms like 'name(arg1,arg2)' or 'name'
    atom_regex = re.compile(r'(\w+)(?:\(([^)]*)\))?')
    
    for match in atom_regex.finditer(model_string):
        name, args_str = match.groups()
        if name in PREDICATE_MAP:
            args = [arg.strip() for arg in args_str.split(',')] if args_str else []
            # Try to convert numerical args to int, but keep op_codes as strings
            processed_args = [int(arg) if arg.isdigit() else arg for arg in args]
            predicate_instance = PREDICATE_MAP[name](*processed_args)
            predicates[name].append(predicate_instance)
    return dict(predicates)

def generate_decision_tree_rule(n, sorder=[]):
    assert 0 < n, "n, the number of symbols, should be greater than 0."
    assert n < 10, "It is too big to generate."
    if len(sorder) != 0:
        assert len(sorder) == n, "Each symbol should have its order."
    else:
        sorder = [(i, i) for i in range(1, 1 + n)]
    sym_order_code = ""
    for (i, j) in sorder:
        sym_order_code += f"sym_order({i}, {j}).\n"

    decision_tree_rule = """
    #external sym(S, V): symbol(S), value(V).

    symbol(1..n).
    value("true";"false").

    1{true(S); false(S); unknown(S)} :- symbol(S), value(V).
    unknown(S) :- not sym(S, "true"), not sym(S, "false"), symbol(S).
    contradiction(S) :- sym(S, "true"), sym(S, "false"), symbol(S).
    unknown(S) :- contradiction(S), symbol(S).

    :- not true(S), sym(S, "true"), symbol(S).
    :- not false(S), sym(S, "false"), symbol(S).

    query(S1) :- O1 = #min{O:sym_order(S, O), unknown(S)}, 
        sym_order(S1, O1), symbol(S1).

    observed(S, V) :- sym(S, V), symbol(S), value(V).
    assumed(S, not_false) :- observed(S, "true"), 
        not sym(S, "false"), symbol(S).
    assumed(S, not_true) :- observed(S, "false"), 
        not sym(S, "true"), symbol(S).

    known(S, "true") :- observed(S, "true"), assumed(S, not_false), symbol(S).
    known(S, "false") :- observed(S, "false"), assumed(S, not_true), symbol(S).
    :- known(S, "true"), known(S, "false"), symbol(S).

    #show unknown/1.
    #show sym/2.
    #show contradiction/1.
    #show query/1.
    %#show sym_order/2.
    #show intent/1.
    """

    decision_tree_rule += "\n" + sym_order_code

    i_rule = ""
    for i in range(0, 2**n):
        i_val = f"{i:0{n}b}"
        i_rule += f"intent(op_{i:0{n}b}) :- "
        for j in range(0, len(i_val)):
            v = i_val[j]
            idx2 = len(i_val) - j
            i_rule += f"known({idx2}, "
            v_str = "\"false\"" if v == "0" else "\"true\""
            i_rule += f"{v_str})"
            if idx2 > 1:
                i_rule += f", "
            else:
                i_rule += f".\n"

    decision_tree_rule += i_rule

    return decision_tree_rule

def postpone_dt(spec, n = 2):
    dt_code = generate_decision_tree_rule(n)
    ctl = Control()
    ctl.add("base", ["n"], dt_code)
    parts = []
    parts.append(("base", [Number(n)]))
    ctl.ground(parts)

    interaction_count = 0
    op_code = None
    predicates = {}
    found_intent = False
    while not found_intent:
        print(f"===== interaction #{interaction_count:02d} =====")
        interaction_count += 1
        if "intent" in predicates:
            found_intent = True
            op_code = predicates["intent"][0].op_code
        elif "query" in predicates:
            if "contradiction" in predicates:
                # release the sym(S) for the contradict for both true and false
                for cont_sym in predicates["contradiction"]:
                    sTrue = String("true")
                    sFalse = String("false")
                    ctl.release_external(Function("sym", cont_sym.sid, sTrue))
                    ctl.release_external(Funciton("sym", cont_sym.sid, sFalse))

            # get the sym(S) from the query
            if predicates["query"][0].sid == 1:
                if spec[0] == True:         # "optimal"
                    sValue = String("true")
                else:
                    sValue = String("false")
            elif predicates["query"][0].sid == 2:
                if spec[1] == True:         # "dependent"
                    sValue = String("true")
                else:
                    sValue = String("false")
            else:
                raise(ValueError, f"Wrong query!\n{predicates}")

            # assign the external sym(S, V)
            sNumber = Number(predicates["query"][0].sid)
            ctl.assign_external(Function("sym", [sNumber, sValue]), True)

            # solve
            with ctl.solve(yield_=True) as ret:
                # parse the result model
                predicates = parse(str(ret.model()))
                for key, value in predicates.items():
                    print(f"{key}: {value}")
                print(f"")
        elif len(predicates) == 0:
            # solve
            with ctl.solve(yield_=True) as ret:
                # parse the result model
                predicates = parse(str(ret.model()))
                for key, value in predicates.items():
                    print(f"{key}: {value}")
                print(f"")
        else:
            for key, value in predicates.items():
                print(f"{key}: {value}")
            print(f"")
            raise(ValueError, f"Wrong predicates:{predicates}")
    return op_code

def resource_change_dt(spec, n = 2):
    dt_code = generate_decision_tree_rule(n)
    ctl = Control()
    ctl.add("base", ["n"], dt_code)
    parts = []
    parts.append(("base", [Number(n)]))
    ctl.ground(parts)

    interaction_count = 0
    op_code = None
    predicates = {}
    found_intent = False
    while not found_intent:
        print(f"===== interaction #{interaction_count:02d} =====")
        interaction_count += 1
        if "intent" in predicates:
            found_intent = True
            op_code = predicates["intent"][0].op_code
        elif "query" in predicates:
            if "contradiction" in predicates:
                # release the sym(S) for the contradict for both true and false
                for cont_sym in predicates["contradiction"]:
                    sTrue = String("true")
                    sFalse = String("false")
                    ctl.release_external(Function("sym", cont_sym.sid, sTrue))
                    ctl.release_external(Funciton("sym", cont_sym.sid, sFalse))

            # get the sym(S) from the query
            if predicates["query"][0].sid == 1:
                if spec[0] == True:         # "optimal"
                    sValue = String("true")
                else:
                    sValue = String("false")
            elif predicates["query"][0].sid == 2:
                if spec[1] == True:         # "dependent"
                    sValue = String("true")
                else:
                    sValue = String("false")
            else:
                raise(ValueError, f"Wrong query!\n{predicates}")

            # assign the external sym(S, V)
            sNumber = Number(predicates["query"][0].sid)
            ctl.assign_external(Function("sym", [sNumber, sValue]), True)

            # solve
            with ctl.solve(yield_=True) as ret:
                # parse the result model
                predicates = parse(str(ret.model()))
                for key, value in predicates.items():
                    print(f"{key}: {value}")
                print(f"")
        elif len(predicates) == 0:
            # solve
            with ctl.solve(yield_=True) as ret:
                # parse the result model
                predicates = parse(str(ret.model()))
                for key, value in predicates.items():
                    print(f"{key}: {value}")
                print(f"")
        else:
            for key, value in predicates.items():
                print(f"{key}: {value}")
            print(f"")
            raise(ValueError, f"Wrong predicates:{predicates}")
    return op_code
