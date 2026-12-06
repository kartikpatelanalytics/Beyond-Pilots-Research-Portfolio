# Beyond Pilots — Subproject 3 computational results

**Draft synthetic simulation report — not empirical evidence.**

## Research design

500 fictional sites over 365 calendar days, with 261 open days. 3 stochastic seed(s), 36 arms per seed, 108 runs. All seeds use the same synthetic input dataset.

Compared no AI, rapid post-pilot rollout (5 to 500 after 28 days), fixed 28-day staged rollout, and adaptive rollout with readiness gates. Stages: 5, 10, 20, 30, 60, 100, 200, 500. Core arms share resource rosters and candidate/governance settings; exposure can differ.

## Core outcomes by scenario (means across seeds)

| Scenario | Rollout | Final active stores | AI store-days | Failure cost (units) | Total cost (units) | Fulfillment |
|---|---|---:|---:|---:|---:|---:|
| baseline | none | 0 | 0 | 11,542,746 | 126,032,211 | 81.62% |
| baseline | direct | 500 | 120,600 | 11,743,822 | 126,505,037 | 81.29% |
| baseline | fixed | 500 | 69,000 | 11,657,990 | 126,321,402 | 81.43% |
| baseline | adaptive | 500 | 55,833 | 11,634,687 | 126,274,083 | 81.47% |
| demand_peak | none | 0 | 0 | 11,828,028 | 126,647,290 | 81.38% |
| demand_peak | direct | 500 | 120,600 | 12,031,201 | 127,121,308 | 81.06% |
| demand_peak | fixed | 500 | 69,000 | 11,944,334 | 126,935,654 | 81.19% |
| demand_peak | adaptive | 500 | 49,500 | 11,909,287 | 126,868,240 | 81.25% |
| staff_shortage | none | 0 | 0 | 11,707,969 | 125,390,076 | 81.36% |
| staff_shortage | direct | 500 | 120,600 | 11,907,422 | 125,861,539 | 81.04% |
| staff_shortage | fixed | 500 | 69,000 | 11,823,131 | 125,679,169 | 81.17% |
| staff_shortage | adaptive | 500 | 49,500 | 11,789,095 | 125,610,923 | 81.23% |
| support_burst | none | 0 | 0 | 11,542,746 | 126,032,211 | 81.62% |
| support_burst | direct | 500 | 120,600 | 11,743,767 | 126,505,050 | 81.29% |
| support_burst | fixed | 500 | 69,000 | 11,657,990 | 126,321,402 | 81.43% |
| support_burst | adaptive | 500 | 55,833 | 11,634,687 | 126,274,083 | 81.47% |
| supplier_disruption | none | 0 | 0 | 11,549,139 | 126,034,017 | 81.61% |
| supplier_disruption | direct | 500 | 120,600 | 11,750,336 | 126,506,965 | 81.28% |
| supplier_disruption | fixed | 500 | 69,000 | 11,664,381 | 126,323,188 | 81.42% |
| supplier_disruption | adaptive | 500 | 55,833 | 11,641,069 | 126,275,871 | 81.46% |
| compound_stress | none | 0 | 0 | 12,049,318 | 126,057,016 | 81.04% |
| compound_stress | direct | 500 | 120,600 | 12,259,564 | 126,538,513 | 80.70% |
| compound_stress | fixed | 500 | 69,000 | 12,165,720 | 126,345,426 | 80.85% |
| compound_stress | adaptive | 500 | 49,500 | 12,130,661 | 126,278,025 | 80.91% |

## Paired rollout contrasts

Each difference is alternative minus direct, matched by scenario and seed. Negative cost differences indicate lower modeled cost, not proof of superiority at equal AI exposure.

| Scenario | Alternative | Mean failure-cost difference | Range across seeds | Mean total-cost difference |
|---|---|---:|---:|---:|
| baseline | none | -201,076 | -218,363 to -178,680 | -472,826 |
| baseline | fixed | -85,831 | -97,546 to -78,360 | -183,635 |
| baseline | adaptive | -109,134 | -150,156 to -78,360 | -230,954 |
| demand_peak | none | -203,173 | -218,994 to -180,012 | -474,018 |
| demand_peak | fixed | -86,867 | -96,848 to -78,806 | -185,654 |
| demand_peak | adaptive | -121,914 | -150,707 to -92,829 | -253,068 |
| staff_shortage | none | -199,452 | -217,226 to -178,426 | -471,463 |
| staff_shortage | fixed | -84,291 | -96,620 to -78,105 | -182,370 |
| staff_shortage | adaptive | -118,326 | -149,193 to -91,580 | -250,616 |
| support_burst | none | -201,021 | -218,418 to -178,604 | -472,839 |
| support_burst | fixed | -85,776 | -97,600 to -78,283 | -183,648 |
| support_burst | adaptive | -109,080 | -150,210 to -78,283 | -230,967 |
| supplier_disruption | none | -201,198 | -218,512 to -178,615 | -472,948 |
| supplier_disruption | fixed | -85,956 | -97,675 to -78,319 | -183,777 |
| supplier_disruption | adaptive | -109,268 | -150,301 to -78,319 | -231,094 |
| compound_stress | none | -210,246 | -226,795 to -188,366 | -481,497 |
| compound_stress | fixed | -93,844 | -104,704 to -86,964 | -193,087 |
| compound_stress | adaptive | -128,902 | -158,610 to -100,987 | -260,488 |

## Hypothesis-related outputs

- H1: pressure vs review completion (h1_pressure_summary.csv).
- H2: candidate errors, correction and review (h2_review_summary.csv).
- H3/H4: resource-matched governance × technology factorial arms in run_summary.csv.
- H5: queue concurrency and delay (h5_queue_summary.csv).
- H6: shortage, surplus, recovered and discarded meals (h6_resource_summary.csv).
- H7: rollout exposures, gate decisions, costs and paired contrasts.

Detailed H1/H2/H5/H6 examples cover direct baseline/compound stress, first seed only.

## Verification and limitations

- Software verification tests passed before experiments; this does not establish predictive validity.
- Forecasting is historical with synthetic candidate noise; not a trained real-world AI model.
- Cost units are hypothetical, not GBP. Recovery is simulated, not verified real circularity.
- Readiness thresholds, resource and behavioral parameters are illustrative, not recommended deployment thresholds.
- Runs use a single synthetic input dataset. Report descriptive paired differences; no empirical significance or causal inference.
- Rollout comparison must account for adoption exposure and final scale. Non-AI is retained as a comparator.
- The integrated model adds background tickets, carried queues, detection/correction and physical constraints; its results are not numerically interchangeable with the earlier teaching scripts.
- Model design, implementation and analysis were AI-assisted.

R analysis status: completed.

## Next research step

Review the generated CSVs, plots and gate outcomes, then develop a consolidated interpretation aligned to Subprojects 1 and 2 and validate assumptions against field data. This automated report is a draft, not the final academic interpretation.
