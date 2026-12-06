"""Run remaining Beyond Pilots computational steps on the current dataset."""
from argparse import ArgumentParser
from datetime import datetime
from pathlib import Path
import shutil
import subprocess
import sys
import json
import pandas as pd

ROOT = Path(__file__).resolve().parent

def call(args):
    subprocess.run(args, cwd=ROOT, check=True)

def fmt(v):
    return f"{v:,.0f}"

def report(out, r_status):
    s = pd.read_csv(out / "run_summary.csv")
    meta = json.loads((out / "run_manifest.json").read_text())
    core = s.loc[s.experiment.eq("core")]
    rows = ["# Beyond Pilots — Subproject 3 computational results",
            "", "**Draft synthetic simulation report — not empirical evidence.**",
            "", "## Research design",
            "", f"500 fictional sites over 365 calendar days, with 261 open days. "
            f"{meta['replicates']} stochastic seed(s), {meta['arms_per_seed']} arms per seed, "
            f"{len(s)} runs. All seeds use the same synthetic input dataset.",
            "", "Compared no AI, rapid post-pilot rollout (5 to 500 after 28 days), "
            "fixed 28-day staged rollout, and adaptive rollout with readiness gates. "
            "Stages: 5, 10, 20, 30, 60, 100, 200, 500. Core arms share resource rosters "
            "and candidate/governance settings; exposure can differ.",
            "", "## Core outcomes by scenario (means across seeds)",
            "", "| Scenario | Rollout | Final active stores | AI store-days | Failure cost (units) | Total cost (units) | Fulfillment |",
            "|---|---|---:|---:|---:|---:|---:|"]
    metrics=["final_active","active_store_days","failure_cost","total_cost","fulfillment_rate"]
    for (sc, policy), g in core.groupby(["scenario","rollout"],sort=False):
        v=g[metrics].mean()
        rows.append(f"| {sc} | {policy} | {fmt(v.final_active)} | {fmt(v.active_store_days)} | "
                    f"{fmt(v.failure_cost)} | {fmt(v.total_cost)} | {v.fulfillment_rate:.2%} |")
    rows += ["", "## Paired rollout contrasts", "",
             "Each difference is alternative minus direct, matched by scenario and seed. Negative cost differences indicate lower modeled cost, not proof of superiority at equal AI exposure.",
             "", "| Scenario | Alternative | Mean failure-cost difference | Range across seeds | Mean total-cost difference |",
             "|---|---|---:|---:|---:|"]
    base=core.loc[core.rollout.eq("direct"),["scenario","seed","failure_cost","total_cost"]]
    a=core.loc[core.rollout.isin(["none","fixed","adaptive"])].merge(base,
            on=["scenario","seed"],validate="many_to_one",suffixes=("","_direct"))
    a["delta_failure"]=a.failure_cost-a.failure_cost_direct
    a["delta_total"]=a.total_cost-a.total_cost_direct
    a[["scenario","seed","rollout","delta_failure","delta_total"]].to_csv(out/"paired_rollout_costs.csv",index=False)
    for (sc,p),g in a.groupby(["scenario","rollout"],sort=False):
        rows.append(f"| {sc} | {p} | {fmt(g.delta_failure.mean())} | {fmt(g.delta_failure.min())} to {fmt(g.delta_failure.max())} | {fmt(g.delta_total.mean())} |")
    rows += ["", "## Hypothesis-related outputs", "",
             "- H1: pressure vs review completion (h1_pressure_summary.csv).",
             "- H2: candidate errors, correction and review (h2_review_summary.csv).",
             "- H3/H4: resource-matched governance × technology factorial arms in run_summary.csv.",
             "- H5: queue concurrency and delay (h5_queue_summary.csv).",
             "- H6: shortage, surplus, recovered and discarded meals (h6_resource_summary.csv).",
             "- H7: rollout exposures, gate decisions, costs and paired contrasts.",
             "", "Detailed H1/H2/H5/H6 examples cover direct baseline/compound stress, first seed only.",
             "", "## Verification and limitations", "",
             "- Software verification tests passed before experiments; this does not establish predictive validity.",
             "- Forecasting is historical with synthetic candidate noise; not a trained real-world AI model.",
             "- Cost units are hypothetical, not GBP. Recovery is simulated, not verified real circularity.",
             "- Readiness thresholds, resource and behavioral parameters are illustrative, not recommended deployment thresholds.",
             "- Runs use a single synthetic input dataset. Report descriptive paired differences; no empirical significance or causal inference.",
             "- Rollout comparison must account for adoption exposure and final scale. Non-AI is retained as a comparator.",
             "- The integrated model adds background tickets, carried queues, detection/correction and physical constraints; its results are not numerically interchangeable with the earlier teaching scripts.",
             "- Model design, implementation and analysis were AI-assisted.",
             "", f"R analysis status: {r_status}.", "",
             "## Next research step", "",
             "Review the generated CSVs, plots and gate outcomes, then develop a consolidated interpretation aligned to Subprojects 1 and 2 and validate assumptions against field data. This automated report is a draft, not the final academic interpretation."]
    (out/"DRAFT_SUBPROJECT_3_REPORT.md").write_text("\n".join(rows)+"\n",encoding="utf-8")

def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("--replicates",type=int,default=3)
    parser.add_argument("--quick",action="store_true")
    args=parser.parse_args()
    if not 1 <= args.replicates <= 100:
        parser.error("replicates must be 1–100")
    for f in ["step1_store_agents.py","results/step5_scale_summary.csv","model.py","run_simulation.py",
              "test_model.py","analyse_results.R","stores.csv","store_days.csv","calendar.csv",
              "support_pools.csv","assumptions.csv","stress_scenarios.csv",
              "incident_hour_proxy.csv","incident_priority_proxy.csv"]:
        if not (ROOT/f).is_file():
            raise SystemExit(f"Missing {f}. Place all files in the existing project folder.")
    out=ROOT/("final_simulation_"+datetime.now().strftime("%Y%m%d_%H%M%S_%f"))
    print("STEP 16A | Verifying integrated model",flush=True)
    call([sys.executable,"-m","unittest","test_model","-v"])
    print("STEPS 13–16 | Rollout, readiness, costs, stress and repeated experiments",flush=True)
    cmd=[sys.executable,"run_simulation.py","--replicates",str(args.replicates),"--out",str(out)]
    if args.quick: cmd.append("--quick")
    call(cmd)
    rscript=shutil.which("Rscript")
    status="not run: Rscript not installed or not on PATH"
    if rscript:
        print("STEP 17 | R analysis",flush=True)
        try:
            call([rscript,"analyse_results.R",str(out)])
            status="completed"
        except subprocess.CalledProcessError:
            status="failed: inspect terminal; Python results retained"
    else:
        print("STEP 17 | Rscript not detected; Python results retained.",flush=True)
    report(out,status)
    print("STEP 18 | Draft results report generated",flush=True)
    print("PYTHON EXPERIMENTS COMPLETE")
    print(f"R status: {status}")
    print(f"Output folder: {out.name}")
    print("Open DRAFT_SUBPROJECT_3_REPORT.md; final academic review still required.")

if __name__=="__main__":
    main()
