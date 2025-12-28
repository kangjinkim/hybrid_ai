% --- Candidate Node Definitions ---
% This file serves as a central registry for all nodes in the system.

% --- Evidence Nodes ---
candidate_node(evidence, task_priority).
node_source(task_priority, request).
candidate_node(evidence, vertiport_congestion).
node_source(vertiport_congestion, environment).
candidate_node(evidence, change_magnitude).
node_source(change_magnitude, request).
candidate_node(evidence, operator_profile).
node_source(operator_profile, history).

% --- Intermediate Nodes ---
candidate_node(intermediate, urgency_level).
node_source(urgency_level, task_priority).
candidate_node(intermediate, schedule_sensitivity).
node_source(schedule_sensitivity, environment).

% --- Intent Nodes ---
candidate_node(intent, scope_intent).
candidate_node(intent, precedence_intent).
candidate_node(intent, request_category_intent).

% --- Elicited Nodes (from user questions) ---
candidate_node(elicited, user_stated_priority).
node_source(user_stated_priority, user_elicited).
candidate_node(elicited, accepts_collateral_delay).
node_source(accepts_collateral_delay, user_elicited).
candidate_node(elicited, user_stated_precedence_policy).
node_source(user_stated_precedence_policy, user_elicited).
candidate_node(elicited, is_time_related).
node_source(is_time_related, user_elicited).
candidate_node(elicited, is_resource_related).
node_source(is_resource_related, user_elicited).
candidate_node(elicited, resource_impact).
node_source(resource_impact, user_elicited).