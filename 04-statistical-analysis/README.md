# Beyond Pilots Subproject 4 — complete synthetic analysis pack
This pack completes the analytical scope of Steps 3–13 using the existing original simulation archive. It does not contain new simulation seeds, primary organisational observations, or expert survey responses. Keep the original archive unchanged; it is not duplicated here.

## Reproduce
1. Python 3.12 or later. Install the dependencies with `python -m pip install -r requirements.txt` (pandas, numpy, matplotlib and scipy; the versions used are in analysis_manifest.json).
2. From this extracted pack, run:
   python analyse_subproject4.py /path/to/final_simulation_20261206_181647_783966.zip --out ./reproduced
3. Outputs are written into reproduced/outputs and reproduced/figures; analysis_manifest.json records the SHA-256 and software versions.
4. Optionally, use the base R script to cross-check selected H3, H4 and H7 contrasts:
   Rscript verify_core_in_R.R /path/to/original.zip ./reproduced
   This check was run on R 4.3.3 on 7 December 2026 and passed. Python is the executed primary analysis. The R check is intentionally a subset, not a full independent reproduction.
5. Run the independent Python checks: python verify_analysis.py /path/to/original.zip ./reproduced
6. Report tables use seed-level means, ranges and conditional MCSE; daily and ticket descriptions are dependent. NaN/blank means undefined/structural NA, never 0.

## File map
- 03*: exploratory run metrics, cell summaries, phase metrics, daily distributions/outliers, within-run rank associations.
- 04*: pressure, capacity, stress, correction and error decomposition.
- 05*: complete factorial cell/simple contrasts and interaction summaries.
- 06*: linked/external ticket distributions and matched stress contrasts.
- 07*: resource outcomes, signed under/over-order and constraints.
- 08*: six rollout contrasts, common calendar full-adoption windows and first 28 open days after each reaches full adoption. NA for non-applicable target/AI-only outcome.
- 09*: Monte Carlo SE and illustrative replication planning grid, not prescribed sample sizes.
- 10*: four matched sensitivity contrasts.
- 12*: gate history reconstructed from underlying daily rows, actual next-window outcomes (treatment-dependent, not forecast validation).
- survey_readiness_validation.md, readiness_survey_items.csv: proposed validation and instrument, not administered.
- model_evaluation_register.csv: consolidated H1–H7 and refinements, all empirical statuses unevaluated.
- verification.json: independent consistency check across analysis files.
- prior_steps/: original Step 1 and 2 deliverable archives documenting the design and frozen estimands.
- Final report (DOCX and PDF): consolidated review copy.
- build_report.py: rebuild the editable report from the included tables and figures (requires python-docx).

All rates ending _pp are scaled to 0–100, and differences in them are percentage points. All monetary-looking values are synthetic units, not pounds. No confirmatory p-values or empirical confidence intervals.
