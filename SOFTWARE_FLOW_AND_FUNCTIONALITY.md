# Intent Recognizer: Functionality and Software Flow

### Overall Functionality

The `intent_recognizer` is a sophisticated system designed to understand a user's ambiguous requests within a complex scheduling environment (the `rcpsp` path suggests a Resource-Constrained Project Scheduling Problem). When a user makes a vague request like "Fix this task" or a specific but incomplete request like "Move this task to Tuesday," the system's goal is to determine the user's true underlying intent.

It achieves this by employing a powerful **hybrid AI approach**, combining:

1.  **Symbolic Reasoning (Answer Set Programming - ASP):** Used to analyze the initial request and context, dynamically determining which user intents are ambiguous and what the high-level causal relationships are for this specific situation.
2.  **Probabilistic Reasoning (Bayesian Networks):** Used to manage uncertainty. It calculates the probabilities of different user intents and intelligently asks clarifying questions to resolve ambiguity, converging on the most likely intent.

The system interactively dialogues with the user, but instead of asking random questions, it uses an information-theoretic approach (Information Gain) to select the single best question that will most efficiently reduce its uncertainty.

### Key Components

The codebase is well-modularized into several key components:

*   `intent_scoping_r5.py`: This is the main entry point and orchestrator. It manages the overall flow, loads configurations, and coordinates the two main reasoning stages.
*   `iterative_r9.py`: This is the core probabilistic engine. It builds the Bayesian Network, runs inference, calculates which question to ask next, and handles the user interaction loop.
*   `syn_r05.lp` & `analyze_request.lp`: These are Answer Set Programming (ASP) files that act as the symbolic knowledge base. They contain logical rules that define how to interpret an initial request and structure the problem for the probabilistic engine.
*   `cpt_library_ambiguous.json`: This is the probabilistic knowledge base. It contains all the Conditional Probability Tables (CPTs) that define the relationships and probabilities between different factors (e.g., how `task_priority` affects `urgency_level`).
*   `question_library.json`: A simple data file that maps internal variable names (e.g., `user_stated_priority`) to human-readable questions and multiple-choice answers for the user.

### Software Flow Explained

The system operates in a sequence of steps, intelligently narrowing down the user's intent.

**Step 1: Initialization and User Input**
1.  The `intent_scoping_r5.py` script starts.
2.  It loads configuration files, including system parameters, file paths, and any pre-existing contextual evidence (e.g., `vertiport_congestion` is `high`).
3.  It prompts the user to select an initial, high-level category for their request (e.g., `time_change`, `resource_change`, or the very vague `general_modification`).

**Step 2: Intent Scoping (Symbolic Reasoning with ASP)**
1.  The user's choice and the contextual evidence are converted into logical "facts" for the ASP solver (e.g., `request_type(time_change).`).
2.  The `run_asp_synthesizer` function executes the `clingo` ASP solver using the rules in the `.lp` files.
3.  The ASP solver analyzes these facts and rules to produce a tailored "plan" for this specific situation. It determines:
    *   **Ambiguous Intents:** Which high-level intents need to be resolved (e.g., `scope_intent`, `precedence_intent`).
    *   **Causal Structure:** The direct causes for each ambiguity. This output, in the form of `causes(parent, child)`, defines the initial edges of the Bayesian Network. This is a key feature, as the network structure is dynamically generated based on the context, rather than being static.

**Step 3: Iterative Disambiguation (Probabilistic Reasoning)**
1.  The main `run_iterative_disambiguation` function in `iterative_r9.py` is called with the ambiguous intents and the network structure from the ASP solver.
2.  **Model Construction:** The `build_and_complete_model` function creates a `pgmpy` Bayesian Network. It takes the initial edges from ASP and recursively traverses the `cpt_library.json` to add all necessary parent nodes, ensuring the network is complete and populating it with the corresponding probabilities.
3.  **Inference Loop:** The system now enters an iterative loop to resolve the ambiguity:
    a. **Infer:** It calculates the current probability distribution for each ambiguous intent (e.g., `scope_intent` is 60% `local_impact` and 40% `global_optimization`).
    b. **Check Confidence:** It checks if the highest probability for each intent is above a pre-defined `CONFIDENCE_THRESHOLD` (e.g., 90%). If all intents are resolved, the loop ends.
    c. **Select Best Question:** If confidence is low, the `select_best_question_to_ask` function calculates the **Information Gain** for every potential question in the `question_library.json`. It identifies the question that will, on average, provide the most information and reduce uncertainty the most.
    d. **Prompt User:** The system asks the user the single most informative question.
    e. **Update Evidence:** The user's answer is added as new, concrete evidence to the Bayesian Network. The loop then repeats with this new information.

**Step 4: Final Decision**
*   Once the loop terminates (either by reaching high confidence or running out of questions), the system presents the final resolved intents.
*   If any intent is still below the confidence threshold, `present_choice_to_user` makes a final appeal to the user, showing the calculated probabilities and asking them to make the final call.

