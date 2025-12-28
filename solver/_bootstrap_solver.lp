% This file contains a robust set of ASP rules for solving the initial
% RCPSP instance during bootstrapping. It is more flexible than a
% tightly-constrained solver by not using pre-calculated LIS values.

% --- Assign a start time for each task ---
% Each task T must start at exactly one time step S.
% We only use the Earliest Start Time (EIS) as a hard lower bound.
1 { start(T,S) : step(S), eis(T,E) <= S } 1 :- task(T), eis(T,E).

% --- Precedence constraints ---
% A successor task (T2) cannot start before its predecessor (T1) has finished.
:- start(T1,S1), start(T2,S2), psrel(T1,T2), dur(T1,D1), S1+D1 > S2.

% --- Resource constraints ---
% A task T is active at time S if S is between its start time and end time.
active(T,S) :- start(T,S1), dur(T,D), S1 <= S, S < S1+D, step(S), task(T), dur(T,D).

% For each resource R and time step S, the sum of requirements (A) from all active tasks
% must not exceed the resource's limit (L).
:- #sum { A,T : active(T,S), rsreq(T,R,A) } > L, limit(R,L), step(S).

% --- Optimization goal: Minimize the makespan ---
% The makespan is the start time of the final dummy task (etask).
estart(S) :- start(T,S), etask(T).
#minimize { S,1 : estart(S) }.
