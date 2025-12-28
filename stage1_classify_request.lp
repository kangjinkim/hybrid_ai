% --- STAGE 1: CLASSIFY REQUEST TYPE ---
% This knowledge base determines the category of a vague request.

% --- INPUT: A vague request type ---
% request_type(general_modification).

% --- LOGIC: Identify the core ambiguity ---
% A general modification request makes the request category ambiguous.
ambiguous_intent(request_category_intent) :- request_type(general_modification).

% --- CAUSES: Define the causal structure for classification ---
% The answers to these two questions directly determine the request category.
causes(is_time_related, request_category_intent) :- ambiguous_intent(request_category_intent).
causes(is_resource_related, request_category_intent) :- ambiguous_intent(request_category_intent).

% --- PRIORITIES: Ensure the category is resolved first ---
query_priority(request_category_intent, 0).

% --- OUTPUTS ---
#show ambiguous_intent/1.
#show causes/2.
#show query_priority/2.