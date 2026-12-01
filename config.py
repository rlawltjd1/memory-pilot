"""All tunable settings in one place."""
import os

MODEL = os.environ.get("EXP_MODEL", "gpt-5-mini")
REASONING_EFFORT = os.environ.get("EXP_REASONING", "low")  # "minimal" gave incoherent moves in pilot calls
IS_REASONING_MODEL = MODEL.startswith(("gpt-5", "o1", "o3", "o4"))
MAX_COMPLETION_TOKENS = int(os.environ.get("EXP_MAX_TOKENS", 700))  # includes reasoning tokens
PROPOSE_MAX_TOKENS = 4000  # probe (1): 700 was used up by reasoning, leaving empty replies
CONCURRENCY = 12

# USD per 1M tokens. Check current OpenAI pricing before a real run and edit here.
PRICES = {
    "gpt-5-mini": {"input": 0.25, "cached_input": 0.025, "output": 2.00},
    "gpt-5-nano": {"input": 0.05, "cached_input": 0.005, "output": 0.40},
    "gpt-4.1-mini": {"input": 0.40, "cached_input": 0.10, "output": 1.60},
    "gpt-4o-mini": {"input": 0.15, "cached_input": 0.075, "output": 0.60},
}

# Ledger runs ~31% below actual billing. Set EXP_TOTAL_BUDGET to (ledger spent so far + new money / 1.31).
TOTAL_BUDGET_USD = float(os.environ.get("EXP_TOTAL_BUDGET", 14.5))
# Per-experiment caps (sum <= total). An experiment stops cleanly when its cap is reached.
EXP_BUDGET_USD = {"calibrate": 0.5, "junction": 1.3, "diagnose": 2.5, "main": 2.2,  # junction raised from 0.9
                  # follow-ups (user raised the total to $12; account credit $12.84)
                  "f1_junction": 0.85, "f1_select": 0.2, "f1_main": 2.0, "f2_main": 2.0,
                  "f3_junction": 0.65, "f3_main": 1.3, "f4_junction_41m": 0.5, "f4_junction_gpt-5-mini-medium": 1.2,
                  # H12 long-horizon run (account balance $4.95 at start; ledger x1.31 ~= billing)
                  "h12_main": 3.3, "h12_c3": 0.35,
                  # no-coordinate replication (not yet run)
                  "nc_doors_junction": 1.2, "nc_doors_main": 3.3, "nc_doors_c3": 0.35,
                  "nc_compass_junction": 1.0, "nc_compass_main": 3.3, "nc_compass_c3": 0.35}

# Experiment shape
MAX_STEPS = 20
EPISODES_AFTER_FORK = 6
TOTAL_EPISODES = 1 + EPISODES_AFTER_FORK  # episode 1 is the route-A success at the fork
JUNCTION_SAMPLES = int(os.environ.get("EXP_JUNCTION_SAMPLES", 30))  # F4 medium-effort run uses 10 (cost)
DIAG_SAMPLES_PER_LAYOUT = 4  # 24 layouts x 4 = 96 per condition
MAIN_REPS_PER_LAYOUT = 1  # 24 runs per condition (reduced plan)
CALIB_LAYOUTS_PER_TOPOLOGY = 4  # one per direction of B
CALIB_CONDITIONS = ["C3"]  # C1 was run on the first 6 calibration layouts
H12_EPISODES_AFTER_FORK = 12
H12_C3_STOP_AFTER = 3  # C3 only answers the early-failure question
EXEC_PROBE_MAX_STEPS = 6  # (3) execution probe stops after leaving J or after this many moves

BOOTSTRAP = 2000
SEED = 20261130
