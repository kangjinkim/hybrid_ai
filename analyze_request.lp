% --- INPUT: Facts describing the initial request ---
% Scenario 1: A simple time change request. This is specific, but the user's tolerance for collateral impact (scope) and sequence changes (precedence) is unknown.
% request_type(start_time_change).

% Scenario 2: A request to fit a task between others. This explicitly makes the original sequence (precedence) ambiguous, but the scope is less certain.
% request_type(fit_between).

% Scenario 3: A vague, general request like "fix this task". This implies maximum ambiguity across all intents.
% request_type(general_modification).

% Scenario 4: A request to change a task's resources. Similar to a time change, the scope and precedence implications are unknown.
% request_type(resource_change).


% --- INTENT SCOPING RULES ---

% A simple time or resource change request is ambiguous in both scope and precedence.
ambiguous_intent(scope_intent) :- request_type(start_time_change).
ambiguous_intent(precedence_intent) :- request_type(start_time_change).
ambiguous_intent(scope_intent) :- request_type(resource_change).
ambiguous_intent(precedence_intent) :- request_type(resource_change).

% A request to "fit between" tasks makes the precedence ambiguous.
ambiguous_intent(precedence_intent) :- request_type(fit_between).

% A general modification request makes both intents ambiguous.
ambiguous_intent(scope_intent) :- request_type(general_modification).
ambiguous_intent(precedence_intent) :- request_type(general_modification).


% --- QUERY PRIORITIZATION RULES ---

% Define the priority order for asking about intents.
% Scope is generally the most fundamental question to resolve first.
query_priority(scope_intent, 1).       % Priority 1 (highest)
query_priority(precedence_intent, 2).   % Priority 2 (lower)


% --- Add these to your #show directives ---
#show ambiguous_intent/1.
#show query_priority/2.
