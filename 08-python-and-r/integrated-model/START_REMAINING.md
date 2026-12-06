# Remaining steps: Beyond Pilots
1. Extract **all files** in this ZIP directly beside your existing
   step1_store_agents.py through step5_scale_up.py and stores.csv.
2. In the existing activated beyond_pilots terminal, run:
   python -m pip install -r remaining_requirements.txt && python run_remaining.py
3. Wait for PYTHON EXPERIMENTS COMPLETE; check R status and the printed
   output folder. No earlier results are overwritten.
4. Rscript must be installed/on PATH for automatic R analysis. If not,
   the Python experiment and draft report still complete. After R is set up:
   Rscript analyse_results.R final_simulation_YOUR_TIMESTAMP
   (replace the folder name with the exact printed name).
5. To do a shorter test only: python run_remaining.py --quick --replicates 1

Steps 13–16 are integrated in model.py and run_simulation.py:
time-based direct/fixed/adaptive rollout, illustrative readiness gates,
operational constraints, food surplus/shortage/recovery, synthetic costs,
background support congestion, stress scenarios, verified experiments,
factorial and sensitivity analysis. Stages match step 5 (5,10,20,30,60,100,200,500).
Step 17 uses analyse_results.R; step 18 produces a draft Markdown report
from the actual run. Final academic interpretation remains to be reviewed.
The rapid comparator starts with the same 5 pilot stores then jumps to 500
after 28 days. Results are synthetic scenario outcomes, not empirical evidence.
