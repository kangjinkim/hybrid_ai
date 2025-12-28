import json
import math
import textwrap
import logging
from pgmpy.models import DiscreteBayesianNetwork
from pgmpy.factors.discrete import TabularCPD
from pgmpy.inference import VariableElimination

logger = logging.getLogger(__name__)

# Define a constant for special user responses to avoid magic strings.
USER_RESPONSE_UNCERTAIN = "i'm_not_sure"

def load_json_file(filepath):
    """
    Loads a JSON file from the given path.

    Args:
        filepath (str): The full path to the JSON file.

    Returns:
        dict: The parsed content of the JSON file.
    """
    with open(filepath, 'r') as f:
        return json.load(f)


def calculate_entropy(distribution):
    """
    Calculates the Shannon entropy of a probability distribution.

    Args:
        distribution (dict): A dictionary representing a probability
                             distribution, e.g., {'state1': 0.7, 'state2': 0.3}.

    Returns:
        float: The calculated entropy in bits.
    """
    entropy = 0.0
    for prob in distribution.values():
        if prob > 0:
            entropy -= prob * math.log2(prob)
    return entropy


def infer_intent(model, evidence, query_variables):
    """
    Performs probabilistic inference on a given model for a set of variables.

    Args:
        model (DiscreteBayesianNetwork): The pgmpy model for inference.
        evidence (dict): A dictionary of observed evidence.
        query_variables (list): A list of variable names to query.

    Returns:
        dict: A dictionary with 'best_state', 'confidence', and 'distribution'.
    """
    inference = VariableElimination(model)
    results = {}
    for var in query_variables:
        query_result = inference.query(
            variables=[var], evidence=evidence, show_progress=False
        )
        names = query_result.state_names[var]
        values = query_result.values
        distribution = {name: prob for name, prob in zip(names, values)}
        max_prob = max(distribution.values())
        best_state = max(distribution, key=distribution.get)

        results[var] = {
            "best_state": best_state,
            "confidence": max_prob,
            "distribution": distribution
        }
    return results


def select_best_question_to_ask(
    current_evidence,
    asked_questions,
    model,
    query_variables,
    question_library,
):
    """
    Calculates information gain for unasked questions and returns the best one.

    This function iterates through all possible unasked questions, calculates
    the expected reduction in total entropy (information gain) for each, and
    selects the one with the highest information gain.

    Args:
        current_evidence (dict): The current state of known evidence.
        asked_questions (set): A set of node names that have already been asked.
        model (DiscreteBayesianNetwork): The Bayesian Network model.
        query_variables (list): The list of ambiguous intent variables.
        question_library (dict): The library of all possible questions.

    Returns:
        tuple: The node name of the best question, its info dictionary, and a
        dictionary containing the information gain for all candidates.
    """
    # Calculate the total current entropy across all ambiguous intents
    current_inference = infer_intent(model, current_evidence, query_variables)
    current_total_entropy = sum(
        calculate_entropy(res['distribution'])
        for res in current_inference.values()
    )
    logger.debug(
        f"Current Total Entropy for {query_variables}: "
        f"{current_total_entropy:.4f} bits"
    )

    candidate_nodes = [
        node for node in question_library
        if node not in asked_questions and node in model.nodes()
    ]
    if not candidate_nodes:
        return None, None, {}

    information_gains = {}
    for node in candidate_nodes:
        logger.debug(f" - Evaluating question about '{node}'...")
        possible_answers = [
            resp for resp in question_library[node]['responses'].values()
            if resp != USER_RESPONSE_UNCERTAIN
        ]
        answer_distribution = infer_intent(
            model, current_evidence, [node]
        )[node]['distribution']

        expected_future_total_entropy = 0.0
        for answer_state, answer_prob in answer_distribution.items():
            if answer_state in possible_answers:
                temp_evidence = current_evidence.copy()
                temp_evidence[node] = answer_state
                future_inference = infer_intent(
                    model, temp_evidence, query_variables
                )
                future_total_entropy = sum(
                    calculate_entropy(res['distribution'])
                    for res in future_inference.values()
                )
                expected_future_total_entropy += (
                    answer_prob * future_total_entropy
                )

        info_gain = current_total_entropy - expected_future_total_entropy
        information_gains[node] = info_gain
        logger.debug(f" - Information Gain for '{node}': {info_gain:.4f} bits")

    if not information_gains:
        return None, None, {}

    best_question_node = max(information_gains, key=information_gains.get)
    best_question_info = question_library[best_question_node]

    logger.info(
        f"[SYSTEM] Optimal question selected: '{best_question_node}' "
        f"(Max Info Gain)"
    )
    return best_question_node, best_question_info, information_gains


def prompt_user(question_info, answer_provider=None):
    """
    Prompts the user with a question and its possible answers.

    If an answer_provider is given, it is called to get the answer
    non-interactively.

    Args:
        question_info (dict): A dictionary from the question library.
            Crucially, this function will now add a 'node_name' key to this
            dictionary before passing it to the answer_provider, making the
            provider's job much easier.
        answer_provider (callable, optional): A function that takes
            question_info and returns an answer.

    Returns:
        str: The state value corresponding to the user's chosen answer.
    """
    if answer_provider:
        # The answer_provider needs the node name to look up the ground truth.
        # The question_info passed to prompt_user already contains this.
        logger.info(
            f"[SYSTEM] Getting answer for '{question_info['question_text']}' "
            "from provider."
        )
        answer = answer_provider(question_info) # Pass the whole dict
        logger.info(f"[SYSTEM] Provider answered: '{answer}'")
        return answer

    print("\n[SYSTEM] Query to User:")
    wrapped_text = textwrap.fill(question_info['question_text'], width=70)
    print(wrapped_text)
    for key, value in question_info['responses'].items():
        print(f"  {key}: {value}")

    while True:
        choice = input("Your choice: ")
        if choice in question_info['responses']:
            return question_info['responses'][choice]
        print("Invalid choice, please try again.")


def present_choice_to_user(final_distribution, answer_provider=None):
    """
    Presents the final ambiguous choice to the user when confidence is low.

    If the system cannot reach a confident conclusion, this function displays
    the remaining options with their probabilities and asks the user to make
    the final decision.

    If an answer_provider is given, it is called to get the answer
    non-interactively.

    Args:
        final_distribution (dict): The final probability distribution. For the
            provider, this dict will be augmented with an 'intent_variable' key.
        answer_provider (callable, optional): A function that takes
            the distribution and returns a choice.

    Returns:
        str: The state value of the intent chosen by the user.
    """
    # The 'intent_variable' key is added to the dict before calling this function.
    if answer_provider:
        logger.info(
            "[SYSTEM] Confidence low. Getting final choice from provider."
        )
        # The provider function will receive the distribution.
        answer = answer_provider(final_distribution)
        logger.info(f"[SYSTEM] Provider chose: '{answer}'")
        return answer

    print(
        "\n[SYSTEM] The system is still uncertain. "
        "Please make the final decision:"
    )
    sorted_dist = sorted(
        final_distribution.items(), key=lambda item: item[1], reverse=True
    )
    options = {}
    for i, (state, prob) in enumerate(sorted_dist, 1):
        print(
            f"  {i}: Choose '{state}' "
            f"(Estimated probability: {prob*100:.1f}%)"
        )
        options[str(i)] = state

    while True:
        choice = input("Your final choice: ")
        if choice in options:
            return options[choice]
        print("Invalid choice, please try again.")


def build_and_complete_model(
    initial_structure,
    query_variables,
    cpt_library,
):
    """
    Completes the graph and builds the pgmpy Bayesian Network model.

    This function performs two key setup steps:
    1.  **Graph Completion**: Starts with the minimal structure from the ASP
        solver and recursively adds all necessary parent nodes from the CPT
        library until the graph is complete.
    2.  **Model Construction**: Constructs the `pgmpy.DiscreteBayesianNetwork`
        object and populates it with CPDs from the library.

    Args:
        initial_structure (list): A list of tuples for the initial edges.
        query_variables (list): The list of the primary intent variables.
        cpt_library (dict): The library of all possible CPTs.

    Returns:
        A validated `pgmpy.DiscreteBayesianNetwork` object.

    Raises:
        ValueError: If the final model fails the pgmpy consistency check.
    """
    logger.info("\n--- Building and Completing Bayesian Network ---")
    # --- Graph Completion Algorithm ---
    nodes_to_add = {node for edge in initial_structure for node in edge}
    if query_variables:
        nodes_to_add.update(query_variables)

    processing_queue = list(nodes_to_add)
    final_nodes = set(nodes_to_add)
    final_structure = list(initial_structure)

    while processing_queue:
        node = processing_queue.pop(0)
        if node in cpt_library:
            parents = cpt_library[node]['variables'][1:]
            for parent in parents:
                if parent not in final_nodes:
                    final_nodes.add(parent)
                    processing_queue.append(parent)
                
                # Add the connecting edge if it doesn't exist
                edge = (parent, node)
                if edge not in final_structure:
                    final_structure.append(edge)

    logger.debug(f"Completed BN structure: {final_structure}")
    
    model = DiscreteBayesianNetwork(final_structure)
    model.add_nodes_from(final_nodes)
    
    for node_name in final_nodes:
        if node_name in cpt_library:
            cpt_data = cpt_library[node_name]
            cpd = TabularCPD(
                variable=cpt_data['variables'][0],
                variable_card=cpt_data['cardinality'][0],
                values=cpt_data['values'],
                evidence=cpt_data['variables'][1:],
                evidence_card=cpt_data['cardinality'][1:],
                state_names=cpt_data['state_names']
            )
            model.add_cpds(cpd)
        else:
            is_root_node = not model.get_parents(node_name)
            if not is_root_node:
                 logger.warning(
                     f"No CPT found for non-root node '{node_name}' "
                     f"in the library."
                 )

    if not model.check_model():
        raise ValueError("Model check failed.")

    logger.info("[SYSTEM] Bayesian Network model built successfully.")
    return model


def run_iterative_disambiguation(
    initial_structure,
    initial_evidence,
    query_variables,
    cpt_library,
    question_library,
    max_iterations,
    confidence_threshold,
    answer_provider=None,
):
    """
    Manages the iterative process of inferring intent and asking questions.

    This is the main disambiguation engine. It builds the Bayesian network,
    then enters a loop to infer probabilities, check for confidence, and if
    needed, select and ask the most informative question. The loop terminates
    when confidence is reached, no more questions are available, or the max
    iteration count is exceeded.

    Args:
        initial_structure (list): The initial BN structure (list of edges).
        initial_evidence (dict): A dictionary of known evidence.
        query_variables (list): The ambiguous intent variables to solve for.
        cpt_library (dict): The library of all possible CPTs.
        question_library (dict): The library of all possible questions.
        max_iterations (int): The maximum number of questions to ask.
        confidence_threshold (float): The probability threshold to consider an
            intent as resolved.
        answer_provider (callable, optional): A function that can provide
            answers to questions and final choices non-interactively.

    Returns:
        dict: A dictionary with the final, resolved decisions.
    """
    # Step 1: Build the complete, validated Bayesian Network model.
    model = build_and_complete_model(
        initial_structure, query_variables, cpt_library
    )

    current_evidence = {
        k: v for k, v in initial_evidence.items() if k in model.nodes()
    }
    bn_history = []
    asked_questions = set()
    iteration_count = 0
    forced_choice_triggered = False
    final_decision = {}

    while iteration_count < max_iterations:
        logger.info(f"\n--- Iteration {iteration_count + 1} ---")
        logger.info(f"Current Evidence: {current_evidence}")

        inference_result = infer_intent(
            model, current_evidence, query_variables
        )

        # Capture the information gain of the first question selected.
        # This will be calculated and stored in the history entry for iteration 1.
        first_question_ig = None
        if iteration_count == 0:
            history_entry_for_ig = {}

        # Log the state of the BN at the start of the iteration
        # This is now done *after* the initial inference to capture the belief state.
        history_entry = {
            "iteration": iteration_count + 1,
            "evidence_at_start": current_evidence.copy(),
            "distributions_at_start": {
                var: res['distribution'] for var, res in inference_result.items()
            }
        }
        # For iteration 0, we hold onto the entry to add IG later.
        # For others, we append directly.
        if iteration_count > 0:
            bn_history.append(history_entry)
        
        is_confident = all(
            res['confidence'] >= confidence_threshold
            for res in inference_result.values()
        )

        for var, result in inference_result.items():
            logger.info(
                f"Inference for '{var}': {result['distribution']}"
            )
            logger.info(f"Confidence = {result['confidence']:.2f}")

        if is_confident:
            logger.info(
                "\n[SYSTEM] Confidence threshold met. Finalizing decision."
            )
            for var, result in inference_result.items():
                final_decision[var] = result['best_state']
            
            return {
                "decision": final_decision,
                "history": bn_history,
                "num_questions_asked": iteration_count,
                "forced_choice_triggered": forced_choice_triggered,
                "first_question_ig": first_question_ig,
            }

        # Identify which query variables are still ambiguous (below threshold)
        remaining_ambiguous_vars = [
            var for var, result in inference_result.items()
            if result['confidence'] < confidence_threshold
        ]

        if not remaining_ambiguous_vars:
            logger.info(
                "\n[SYSTEM] No intents remain below confidence threshold. "
                "Finalizing..."
            )
            break

        best_question_node, best_question_info, gains = select_best_question_to_ask(
            current_evidence,
            asked_questions,
            model,
            remaining_ambiguous_vars,
            question_library,
        )

        if iteration_count == 0:
            history_entry_for_ig.update(history_entry) # Merge the two dicts
            history_entry_for_ig['information_gain_values'] = gains
            if gains:
                first_question_ig = max(gains.values()) if gains else 0.0
            bn_history.append(history_entry_for_ig)
        else:
            history_entry['information_gain_values'] = gains

        if best_question_node is None:
            logger.info(
                "\n[SYSTEM] No more informative questions available to ask."
            )
            break

        user_response = prompt_user(best_question_info, answer_provider)
        asked_questions.add(best_question_node)

        # Record the question and answer in the history
        history_entry['question_asked'] = best_question_node
        history_entry['question_text'] = best_question_info['question_text']
        history_entry['user_response'] = user_response

        if user_response != USER_RESPONSE_UNCERTAIN:
            current_evidence[best_question_node] = user_response
            
        iteration_count += 1

    logger.info("\n--- Loop Terminated ---")
    final_inference = infer_intent(model, current_evidence, query_variables)

    for var, result in final_inference.items():
        if result['confidence'] >= confidence_threshold:
            final_decision[var] = result['best_state']
        else:
            # Log that a forced choice is being presented to the user.
            forced_choice_info = {
                "reason": "Confidence threshold not met",
                "intent_variable": var,
                "presented_distribution": result['distribution']
            }
            if bn_history:
                bn_history[-1]['forced_choice_info'] = forced_choice_info

            # This was the bug: it was overwriting the whole dict.
            # It should only set the value for the current variable 'var'.
            forced_choice_triggered = True
            final_decision[var] = present_choice_to_user(
                # Pass the intent variable name to the provider
                {**result['distribution'], "intent_variable": var},
                answer_provider
            )


    # Return the final results dictionary
    return {
        "decision": final_decision,
        "history": bn_history,
        "num_questions_asked": iteration_count,
        "forced_choice_triggered": forced_choice_triggered,
        "first_question_ig": first_question_ig,
    }
