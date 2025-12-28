import re
from collections import defaultdict
#from rcpsp import RCPSP
from .rcpsp import RCPSP
import sys

sys.path.append('./generator')
from instance import task

class Reschedule(RCPSP):
    def __init__(self, req, timeout=0, weather_conditions="clear"):
        self.tasks_dict = {}
        self.active_tasks = {}
        self.resource_margin = {}
        self.start = {}
        self.forest = None
        self.request = req
        self.weather_conditions = weather_conditions
        self.g = defaultdict(set)
        super().__init__(timeout)
        self.original_c = [] # To be populated after loading instance
        self.c_profile = None

    def load_current_schedule(self, *, sol_file="", buff=""):
        msg = f"Either sol_file or buff should be given!"
        assert sol_file != "" or buff != "", msg

        if sol_file != "":
            buff = ""
            with open(sol_file, encoding="utf-8") as f:
                read_data = f.read()
                buff += read_data

        predicates = self.parse_solution(buff)
        self.start = predicates["start"]
        self.total_dur = predicates["total_dur"]

        self.etask = max(self.start.keys())

        ### calculate the tasks_dict
        for j in self.J:
            self.tasks_dict[j] = task(j, self.p[j], self.u[j])

        for (pid, sid) in self.S:
            p, s = self.tasks_dict[pid], self.tasks_dict[sid]
            p.succ.add(s)
            s.pred.add(p)

        ### count active_tasks
        for i in range(self.total_dur + 1):
            self.active_tasks[i] = set([
                j for j in self.J
                    if self.start[j] <= i < self.start[j] + self.p[j]
            ])
        for i in range(self.total_dur + 1, 4 * self.total_dur + 1):
            self.active_tasks[i] = set()

        ### calculate resource_margin
        rs = set()
        for j in self.J:
            rs |= self.get_rset(j)
        for i in range(self.total_dur + 1):
            margin = {}
            for ri in rs:
                ri_sum = 0
                for ti in self.active_tasks[i]:
                    for ti_ri, ri_a in enumerate(self.u[ti]):
                        if ti_ri == ri:
                            ri_sum += ri_a
                margin[ri] = self.R[ri] - ri_sum
            self.resource_margin[i] = margin
        for i in range(self.total_dur + 1, 4 * self.total_dur + 1):
            self.resource_margin[i] = {ri: self.R[ri] for ri in rs}

        ### construct a graph
        self.construct_a_graph()

    def setup_problem(self):
        # 1. Store original capacities if not already stored
        if not self.original_c and self.c:
            self.original_c = list(self.c)

        # 2. Makespan Wall: Extend the solver horizon
        # Default RCPSP horizon is often tight (sum of durs). 
        # We enforce a "Wall" at 2x the initial schedule duration to allow "Waiting".
        # self.total_dur comes from the initial solution load.
        current_horizon = self.total_dur
        expanded_horizon = int(current_horizon * 2)
        # Ensure horizon is at least covering the current active tasks end
        max_active = max(self.active_tasks.keys()) if self.active_tasks else 0
        expanded_horizon = max(expanded_horizon, max_active + 20)
        
        self.T = range(expanded_horizon) 
        
        # 3. Define Weather Parameters (Time-Dependent)
        storm_duration_ratio = 0.0
        capacity_factor = 1.0
        
        if self.weather_conditions == "rain":
            storm_duration_ratio = 0.30  # 30% of time
            capacity_factor = 0.8
        elif self.weather_conditions == "storm":
            storm_duration_ratio = 0.50  # 50% of time
            capacity_factor = 0.8
            
        storm_steps = int(expanded_horizon * storm_duration_ratio)
        
        # 4. Build Profile (c_profile[t][r])
        # We must initialize c_profile for ALL t in self.T and ALL r in self.R
        self.c_profile = defaultdict(dict)
        
        for t in self.T:
            for r in self.R:
                # Default to full capacity
                limit = self.c[r] # self.c currently holds the static limit from parsing
                
                # Apply Weather Window if within storm duration
                # Assumption: Storm starts immediately at t=0
                if t < storm_steps:
                    # Only apply to Landing Pads (0) and Charging Bays (1) as per plan
                    if r in [0, 1]:
                        limit = int(limit * capacity_factor)
                
                self.c_profile[t][r] = limit

        # 5. Regenerate Variables (self.x) for the new Horizon (self.T)
        self.set_objective()

        super().set_constraints()

    def adjust_resource_margin(self):
        task, timestep = self.request.task, self.request.desired_time
        print(f"  => adjust_resource_margin #1, max(resource_margin_key):" + \
              f"{max(self.resource_margin.keys())}")
        print(f"  => request:{self.request}")

        # remove assigned resources of the task from the original assignment
        for i in range(self.start[task], self.start[task] + self.p[task]):
            for ri, a in enumerate(self.u[task]):
                if a > 0:
                    self.resource_margin[i][ri] += a

        # change the required resource amount for "resource_req"
        if self.request.request_type == "resource_req":
            rs = self.request.required_resource
            ra = self.request.resource_amount
            self.u[task][rs] = ra

        # add resource of the task to the desired time slot
        for i in range(timestep, timestep + self.p[task]):
            for ri, a in enumerate(self.u[task]):
                if i not in self.resource_margin:
                    self.resource_margin[i] = {}
                self.resource_margin[i][ri] -= a

    def construct_a_graph(self):
        [self.g[p].add(s) for p, s in self.S]

    def reachable(self, source, target):
        found = False
        visited = set()
        queue = [(source, v) for v in self.g[source]]

        while len(queue) > 0:
            (u, v) = queue.pop(0)
            if (u, v) in visited:
                continue
            visited.add((u, v))
            if v == target:
                found = True
                break
            queue += [(v, w) for w in self.g[v]]
        return found

    def calculate_earliest_start_time(self, task_id, memo=None):
        """
        Recursively calculates the earliest possible start time (EST) for a task
        by considering its full chain of predecessors. Uses memoization for efficiency.
        """
        if memo is None:
            memo = {}
        if task_id in memo:
            return memo[task_id]

        task_obj = self.tasks_dict.get(task_id)
        if not task_obj or not task_obj.pred:
            # Base case: task has no predecessors, so its EST is 0.
            memo[task_id] = 0
            return 0

        max_pred_finish_time = max(self.calculate_earliest_start_time(p.tid, memo) + self.p[p.tid] for p in task_obj.pred)
        memo[task_id] = max_pred_finish_time
        return max_pred_finish_time

    def parse_solution(self, buff):
        start_pattern = re.compile(r'start\((\d+),\s(\d+)\)')
        total_dur_pattern = re.compile(r'total_dur\((\d+)\)')
        predicates = {
            "start": {
                int(match.group(1)): int(match.group(2))
                    for match in start_pattern.finditer(buff)
            },
            "total_dur": [
                int(match.group(1)) 
                    for match in total_dur_pattern.finditer(buff)
            ][0]
        }
        return predicates

    def gather_respected_tasks(self):
        timestep = self.request.desired_time
        respected = set()
        for i in range(timestep):
            for ti in self.active_tasks[i]:
                if ti not in self.active_tasks[timestep]:
                    respected.add(ti)
        return respected

    def gather_respected_after(self, respected, dependent):
        respected2 = set() | respected
        dependent2 = set() | dependent
        visited = set()
        task, timestep = self.request.task, self.request.desired_time

        # 1. get the active tasks
        # 2. check if each one in the a.t list has its pred.
        # 2.1 the one should not be within the d.time and its duration.
        # 2.2 if it is overlapped with the range, it should be dependent.
        # 3. if it has pred. check if it is respected
        # 4. if it is respected, check if it has no more pred. or
        # 5. if it has more pred, all they are also repsected.
        # 6. if so, the corresponding one should also be repsected.
        # 7. if not, it should be dependent.

        task_dur = timestep + self.p[task]
        max_time = max(self.active_tasks.keys())

        critical_range = range(timestep, task_dur)
        range_of_interest = range(task_dur, max_time + 1)
        succs = set([s for p, s in self.S])
        for i in range_of_interest:
            for ti in self.active_tasks[i]:
                if ti in visited:
                    continue
                visited.add(ti)

                if self.reachable(task, ti):
                    # The opposite, reachable(ti, task), should be checked
                    # priorly by interpreting the intent.
                    dependent2.add(ti)
                    continue

                if ti in respected2 or ti in dependent2:
                    continue

                if self.start[ti] in critical_range:
                    dependent2.add(ti)
                    continue

                if ti in succs:
                    found_dependent = False
                    for p, s in [(p, s) for p, s in self.S if s == ti]:
                        if p not in respected2:
                            # We assume that the timesteps before the task_dur 
                            # have been explored.
                            # [x] check if p is in critical range
                            # [x] check if p has the common resource req.
                            found_dependent = True
                            break
                    if found_dependent:
                        dependent2.add(ti)
                        continue

                respected2.add(ti)

        return (respected2, dependent2)

    def get_rset(self, j):
        return set([r for r, a in enumerate(self.u[j]) if a != 0])

    def classify_dependents(self):
        task, timestep = self.request.task, self.request.desired_time
        dependents, respected = set(), set()
        t_rs = self.get_rset(task)
        for i in range(timestep, timestep + self.p[task]):
            for ti in set(self.active_tasks[i]) - dependents:
                # if ti is a successor task of one of dependents, so it is.
                is_the_successor = False
                for tj in dependents:
                    if self.reachable(tj, ti):
                        is_the_successor = True
                        dependents.add(ti)
                        break
                if is_the_successor:
                    continue

                ti_rs = self.get_rset(ti)
                if len(t_rs & ti_rs) == 0:
                #if len(t_rs & self.get_rset(ti)) == 0:
                    respected.add(ti)
                    continue

                limit_exceeded = False
                for ri in t_rs:
                    if ri in ti_rs:
                        if self.resource_margin[i][ri] < 0:
                            limit_exceeded = True
                            dependents.add(ti)

                if not limit_exceeded:
                    respected.add(ti)

        return (dependents, respected)

    def unlink_precedence_relation(self):
        task = self.request.task

        ### get its pred. tasks
        preds = self.tasks_dict[task].pred.copy()

        ### unlink the pred. relation
        self.tasks_dict[task].pred = set()
        for pred in preds:
            self.tasks_dict[pred.tid].succ.remove(self.tasks_dict[task])

        ### get its succ. tasks
        succs = self.tasks_dict[task].succ.copy()

        ### unlink the succ. relation
        self.tasks_dict[task].succ = set()
        for succ in succs:
            self.tasks_dict[succ.tid].pred.remove(self.tasks_dict[task])

        ### link its pred. to is succ.
        pred_succ_set = set()
        for succ in succs:
            ### add preds to succ's pred
            self.tasks_dict[succ.tid].pred |= preds

            ### add succ to pred's succ
            for pred in preds:
                self.tasks_dict[pred.tid].succ.add(succ)
                ### add (pred, succ) pair for the new psrel
                pred_succ_set.add((pred.tid, succ.tid))

        ### remove this from psrel
        pred_task_set = set()
        for pred in preds:
            for p, s in self.S:
                if pred.tid == p and s == task:
                    pred_task_set.add((p, s))

        task_succ_set = set()
        for succ in succs:
            for p, s in self.S:
                if p == task and s == succ.tid:
                    task_succ_set.add((p, s))

        for (p, s) in pred_task_set:
            self.S.remove((p, s))

        for (p, s) in task_succ_set:
            self.S.remove((p, s))

        for (p, s) in pred_succ_set:
            self.S.append((p, s))

        self.tasks_dict[0].succ.add(task)
        self.tasks_dict[self.etask].pred.add(task)

        self.S.append((0, task))
        self.S.append((task, self.etask))

