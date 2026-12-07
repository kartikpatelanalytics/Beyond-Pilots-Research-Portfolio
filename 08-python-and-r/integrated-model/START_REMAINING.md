# Running the integrated model: Beyond Pilots
See `REPRODUCIBILITY.md` in the repository root for the full step-by-step guide. In short:

1. Put the contents of `06-datasets/synthetic-inputs/`, `08-python-and-r/learning-steps/` and this folder together in one working directory.
2. Install the dependencies:
   `python -m pip install -r remaining_requirements.txt`
3. Run the five learning steps in order. They create the `results/` folder that the integrated runner needs:
   `python step1_store_agents.py`, then `step2_manager_agents.py`, `step3_support_agents.py`, `step4_governance.py` and `step5_scale_up.py`.
4. Run a short test first (`python run_remaining.py --quick --replicates 1`), then the full batch (`python run_remaining.py`, under a minute on a laptop).
5. Wait for PYTHON EXPERIMENTS COMPLETE and note the printed output folder. No earlier results are overwritten.
6. Rscript must be installed and on PATH for the automatic R analysis. Otherwise the Python experiment and draft report still complete, and you can run the R step afterwards:
   `Rscript analyse_results.R final_simulation_YOUR_TIMESTAMP`

Steps 13–16 are integrated in model.py and run_simulation.py:
time-based direct/fixed/adaptive rollout, illustrative readiness gates,
operational constraints, food surplus/shortage/recovery, synthetic costs,
background support congestion, stress scenarios, verified experiments,
factorial and sensitivity analysis. Stages match step 5 (5,10,20,30,60,100,200,500).
Step 17 uses analyse_results.R; step 18 produces a draft Markdown report
from the actual run. Final academic interpretation remains to be reviewed.
The rapid comparator starts with the same 5 pilot stores then jumps to 500
after 28 days. Results are synthetic scenario outcomes, not empirical evidence.
