% --- Evidence Facts (Example) ---
%evidence(request, task_priority, emergency).
%evidence(request, change_magnitude, major).
%evidence(environment, vertiport_congestion, high).
%evidence(history, operator_profile, operator_a).

% --- Candidate Node Definitions ---
candidate_node(evidence, task_priority).
node_source(task_priority, request).
candidate_node(evidence, vertiport_congestion).
node_source(vertiport_congestion, environment).
candidate_node(intermediate, urgency_level).
node_source(urgency_level, task_priority).
candidate_node(intermediate, schedule_sensitivity).
node_source(schedule_sensitivity, environment).
candidate_node(intent, scope_intent).
candidate_node(intent, precedence_intent).
candidate_node(elicited, user_stated_priority).
node_source(user_stated_priority, user_elicited).
candidate_node(elicited, accepts_collateral_delay).
node_source(accepts_collateral_delay, user_elicited).
candidate_node(elicited, user_stated_precedence_policy).
node_source(user_stated_precedence_policy, user_elicited).


% --- Node Activation Rules ---
active_node(Factor) :- evidence(_, Factor, _).
active_node(urgency_level) :- evidence(request, task_priority, emergency).
% CORRECTED: Changed 'vip_passenger' to match lowercase convention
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
dominance_level(request, 1). % Request type itself is a low-priority cause trigger.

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


% --- Reason/Justification Rules ---
reason(active_node(urgency_level), "The task's high priority requires an assessment of its urgency.") :-
    active_node(urgency_level).
reason(active_node(schedule_sensitivity), "Current environmental conditions require assessing overall schedule sensitivity.") :-
    active_node(schedule_sensitivity).
reason(causes(urgency_level, scope_intent), "Task urgency is the primary factor for determining the required scope.") :-
    causes(urgency_level, scope_intent).
reason(causes(schedule_sensitivity, scope_intent), "High schedule sensitivity is the primary factor for determining the required scope.") :-
    causes(schedule_sensitivity, scope_intent).
reason(causes(operator_profile, scope_intent), "In this routine situation, the operator's historical preference is the primary factor for scope.") :-
    causes(operator_profile, scope_intent).
reason(causes(user_stated_priority, scope_intent), "The user's stated priority is the deciding factor for the schedule's scope.") :-
    causes(user_stated_priority, scope_intent).
reason(causes(accepts_collateral_delay, scope_intent), "The user's preference on collateral delay is a key factor for the schedule's scope.") :-
    causes(accepts_collateral_delay, scope_intent).
reason(causes(schedule_sensitivity, precedence_intent), "High schedule sensitivity is a key factor for deciding on precedence.") :-
    causes(schedule_sensitivity, precedence_intent).
reason(causes(user_stated_precedence_policy, precedence_intent), "The user's stated policy is the deciding factor for handling precedence.") :-
    causes(user_stated_precedence_policy, precedence_intent).


% --- Show Directives ---
#show causes/2.
#show potential_cause/2.
#show dominant_cause_exists/2.
#show active_node/1.
