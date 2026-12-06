# Reproduce the work
The original result archive is retained unchanged. Subproject 4 was previously run in Python against it, with 16 independent final consistency checks. Subproject 3 R descriptive output exists; the optional Subproject 4 R cross-check has not been executed.

## Run the integrated simulation
1. Install Python 3.11 and R (R is optional for Python-only execution).
2. Copy the contents of `06-datasets/synthetic-inputs/` and `08-python-and-r/learning-steps/` into a new working directory. Then copy all files from `08-python-and-r/integrated-model/` into that same directory. Keep the originals unchanged.
3. In a terminal opened in the working directory:
   ```bash
   python -m pip install -r remaining_requirements.txt
   python run_remaining.py --quick --replicates 1
   python run_remaining.py
   ```
4. The runner creates a timestamped output folder, runs tests, executes the simulations and attempts R analysis. See START_REMAINING.md and MODEL_GUIDE.md in the integrated-model folder.
5. If R was not available, run `Rscript analyse_results.R final_simulation_YOUR_TIMESTAMP` using the actual output directory.
6. For direct input generation, use the source downloads and instructions in the synthetic inputs README. Preserve original filenames.

## Reproduce the advanced statistics
From `04-statistical-analysis/`:
```bash
python -m pip install numpy pandas matplotlib
python analyse_subproject4.py ../10-results-and-visualisations/final_simulation_20261206_181647_783966.zip --out ./reproduced
python verify_analysis.py ../10-results-and-visualisations/final_simulation_20261206_181647_783966.zip ./reproduced
```
Optional subset cross-check (not previously executed):
```bash
Rscript verify_core_in_R.R ../10-results-and-visualisations/final_simulation_20261206_181647_783966.zip ./reproduced
```
Review analysis_manifest.json, verification.json, and the original run_manifest.json for exact versions and checksums. Release review on 6 December 2026: all five Python model unit tests and all 16 statistical consistency checks passed. The full 108-run simulation and optional R cross-check were not rerun during this packaging step.
