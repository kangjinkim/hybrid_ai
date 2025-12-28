% --- STAGE 2: DETERMINE INTENT DETAILS (SCOPE & PRECEDENCE) ---
% This knowledge base takes a classified request and determines the
% user's intent regarding scope and precedence.

% --- INPUT: The resolved request category from Stage 1 or a direct request ---
% evidence(system, request_category_intent, time_only).
% request_type(time_change).

% --- BRIDGE: Convert Stage 1 output to Stage 2 input ---
request_type(time_change) :- evidence(system, request_category_intent, time_only).
request_type(resource_change) :- evidence(system, request_category_intent, resource_only).
request_type(time_change) :- evidence(system, request_category_intent, time_and_resource).
request_type(resource_change) :- evidence(system, request_category_intent, time_and_resource).

% --- LOGIC: Identify remaining ambiguities based on request type ---
ambiguous_intent(scope_intent) :- request_type(time_change).
ambiguous_intent(precedence_intent) :- request_type(time_change).
ambiguous_intent(scope_intent) :- request_type(resource_change).
ambiguous_intent(precedence_intent) :- request_type(resource_change).

% A request to "fit between" tasks makes the precedence ambiguous.
ambiguous_intent(precedence_intent) :- request_type(fit_between).

% --- PRIORITIES: Define query order for details ---
query_priority(scope_intent, 1).
query_priority(precedence_intent, 2).

% --- CAUSAL STRUCTURE: All rules for scope/precedence ---

% --- Node Activation Rules ---
active_node(Factor) :- evidence(_, Factor, _).
active_node(urgency_level) :- evidence(request, task_priority, emergency).
active_node(urgency_level) :- evidence(request, task_priority, vip_passenger).
active_node(schedule_sensitivity) :- evidence(environment, vertiport_congestion, high).
active_node(schedule_sensitivity) :- evidence(environment, vertiport_congestion, critical).
active_node(schedule_sensitivity) :- evidence(environment, weather_condition, hazardous).
active_node(user_stated_priority).
active_node(accepts_collateral_delay).
active_node(user_stated_precedence_policy).
active_node(Y) :- ambiguous_intent(Y).

% --- Potential Cause Rules ---
potential_cause(urgency_level, scope_intent) :- active_node(urgency_level).
potential_cause(urgency_level, precedence_intent) :- active_node(urgency_level).
potential_cause(schedule_sensitivity, scope_intent) :- active_node(schedule_sensitivity).
potential_cause(schedule_sensitivity, precedence_intent) :- active_node(schedule_sensitivity).
potential_cause(change_magnitude, scope_intent) :- evidence(request, change_magnitude, major).
potential_cause(operator_profile, scope_intent) :- active_node(operator_profile), not evidence(request, task_priority, emergency).
potential_cause(user_stated_priority, scope_intent).
potential_cause(accepts_collateral_delay, scope_intent).
potential_cause(user_stated_precedence_policy, precedence_intent).

% --- Dominance Hierarchy ---
dominance_level(user_elicited, 5).
dominance_level(environment, 5).
dominance_level(task_priority, 5).
dominance_level(history, 2).
dominance_level(request, 1).

dominant_cause_exists(X, Y) :-
    potential_cause(X, Y),
    potential_cause(Z, Y),
    X != Z,
    node_source(X, SourceX), dominance_level(SourceX, LevelX),
    node_source(Z, SourceZ), dominance_level(SourceZ, LevelZ),
    LevelZ > LevelX.

causes(X, Y) :-
    potential_cause(X, Y),
    not dominant_cause_exists(X, Y),
    ambiguous_intent(Y).

% --- OUTPUTS ---
#show ambiguous_intent/1.
#show query_priority/2.
#show causes/2.