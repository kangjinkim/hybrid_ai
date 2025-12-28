# Intent-Driven UAM Scheduling with a Hybrid AI Framework

This project implements a hybrid AI framework for robustly interpreting user intent in dynamic UAM (Urban Air Mobility) scheduling environments. It uses Answer Set Programming (ASP) for symbolic reasoning and Bayesian Networks for probabilistic inference to translate ambiguous user requests into new, feasible schedules using a Mixed-Integer Linear Programming (MILP) solver.

## 1. Project Setup

This guide assumes you have Python 3.8 or newer installed. We will use `uv` for fast and efficient package management.

### 1.1. Install `uv`

`uv` is a fast Python package installer and resolver. You can install it with:

```bash
# On macOS and Linux
curl -LsSf https://astral.sh/uv/install.sh | sh

# On Windows
powershell -c "irm https://astral.sh/uv/install.ps1 | iex"
```

### 1.2. Create a Virtual Environment

It's best practice to work in a virtual environment. Create and activate one using `uv`:

```bash
# Create a virtual environment named .venv
uv venv

# Activate the environment
# On macOS and Linux
source .venv/bin/activate

# On Windows
.venv\Scripts\activate
```

### 1.3. Install Dependencies

Install all required packages from the `requirements.txt` file using `uv`:

```bash
uv pip install -r requirements.txt
```

**Note on Solvers:** The `pulp` library uses a solver to solve the MILP problems. The default CBC solver is included with the `pulp` installation and is sufficient for running the experiments.

## 2. Running the Code

The core logic of the framework is demonstrated through a case study and can be extended via the experimental batch runner.

### 2.1. Running a Single Case Study

To run a single rescheduling instance, you would typically execute a script that:
1.  Loads a baseline RCPSP problem.
2.  Defines a user request (e.g., "move task 9 to time 11").
3.  Invokes the `Hybrid Intent Recognition` module.
4.  Feeds the resolved intent to the `Intent-Aware Rescheduling` module.
5.  Generates the comparative Gantt chart visualization.

### 2.2. Running the Numerical Experiment Batch

You can run a batch experiment to evaluate dialogue efficiency. To run this, you will need to implement and execute `run_experiment_batch.py`.

1.  **Implement `run_experiment_batch.py`**: Create this script following the logic in Algorithm 1 of the manuscript. This script will generate scenarios, run both the "proposed" and "baseline" systems, and log the results.

2.  **Execute the script**:
    ```bash
    python run_experiment_batch.py
    ```

3.  **Analyze Results**: The script will produce `experiment_results.csv`, which can be analyzed using a separate script or a data analysis tool like a Jupyter Notebook to validate the hypotheses outlined in Section 4 of the manuscript.