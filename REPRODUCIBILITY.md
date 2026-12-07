# Reproduce the work
The original result archive is retained unchanged. Everything below was rerun on 7 December 2026 (Python 3.13, R 4.3.3):

- The full 108-run simulation reproduced `run_summary.csv`, `daily_network.csv`, `paired_rollout_costs.csv` and `rollout_gates.csv` byte-for-byte. `across_seed_summary.csv` differs only in floating-point rounding (around the 12th decimal place).
- The Subproject 4 analysis reproduced every file in `04-statistical-analysis/outputs/` byte-for-byte, and all 16 consistency checks passed.
- The base-R cross-check (`verify_core_in_R.R`) and the Subproject 3 R analysis (`analyse_results.R`) both ran and passed.
- All five model unit tests passed.

## Requirements
- Python 3.12 or later (the original analysis used 3.12.16).
- R 4.x is optional and only needed for the R checks. Base R only, so no packages are required.
- Install the Python dependencies from the repository root: `python -m pip install -r requirements.txt`

## Run the integrated simulation
1. Create a new, empty working directory. Copy into it the contents of `06-datasets/synthetic-inputs/`, then `08-python-and-r/learning-steps/`, then `08-python-and-r/integrated-model/`. Keep the originals unchanged.
2. In a terminal opened in the working directory, run the five learning steps in order. They create the `results/` folder that the integrated runner depends on:
   ```bash
   python step1_store_agents.py
   python step2_manager_agents.py
   python step3_support_agents.py
   python step4_governance.py
   python step5_scale_up.py
   ```
3. Run the tests, a short check and then the full batch (the full batch takes under a minute on a laptop):
   ```bash
   python -m pytest -q test_model.py
   python run_remaining.py --quick --replicates 1
   python run_remaining.py
   ```
4. The runner creates a timestamped output folder, executes the simulations and attempts the R analysis. See `START_REMAINING.md` and `MODEL_GUIDE.md` in the integrated-model folder.
5. If R was not available, run `Rscript analyse_results.R final_simulation_YOUR_TIMESTAMP` using the actual output directory.
6. To regenerate the synthetic inputs themselves, use the source downloads and instructions in the synthetic inputs README. Preserve the original filenames.

## Reproduce the advanced statistics
From `04-statistical-analysis/`:
```bash
python analyse_subproject4.py ../10-results-and-visualisations/final_simulation_20261206_181647_783966.zip --out ./reproduced
python verify_analysis.py ../10-results-and-visualisations/final_simulation_20261206_181647_783966.zip ./reproduced
```
Optional base-R cross-check of selected H3, H4 and H7 contrasts:
```bash
Rscript verify_core_in_R.R ../10-results-and-visualisations/final_simulation_20261206_181647_783966.zip ./reproduced
```
Review `analysis_manifest.json`, `verification.json` and the original `run_manifest.json` for exact versions and checksums.
