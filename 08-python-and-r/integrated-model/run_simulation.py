"""Run the fully integrated Beyond Pilots synthetic ABM; Python 3.11."""
from argparse import ArgumentParser
from dataclasses import asdict, replace
from pathlib import Path
import hashlib
import json
import platform
import time
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from model import InputData, Arm, simulate

KEYS=["experiment","scenario","rollout","governance","technology","support_multiplier","recovery_multiplier","seed"]

def arms_for(data,quick):
    scenarios=["baseline","compound_stress"] if quick else list(data.scenarios.index)
    arms=[Arm(r,s) for s in scenarios for r in ("none","direct","fixed","adaptive")]
    # H3/H4: hold rollout and exogenous inputs fixed while crossing independent factors.
    for scenario in ("baseline","compound_stress"):
        for gov in ("fixed","adaptive"):
            for tech in ("low","high"):
                arms.append(Arm("direct",scenario,gov,tech,"factorial"))
    # Sensitivity arms are explicitly separate from resource-matched core policies.
    arms.extend([Arm("adaptive","compound_stress",experiment="sensitivity_support",support_multiplier=2),
                 Arm("direct","baseline",experiment="sensitivity_recovery",recovery_multiplier=0),
                 Arm("adaptive","baseline",experiment="sensitivity_gate"),
                 Arm("adaptive","compound_stress",experiment="sensitivity_effort")])
    return arms

def variables(data,arm):
    p=data.params
    # Illustrative alternative thresholds; never select on desirable outcomes.
    if arm.experiment=="sensitivity_gate":
        p=replace(p,gate_review_min=.75,gate_support_min=.70,gate_service_min=.70,gate_overall_min=.78,gate_severe_unresolved_max=.10)
    if arm.experiment=="sensitivity_effort":
        p=replace(p,review_effort=20,support_effort=40)
    return p

def summary(d):
    totals=d.groupby(KEYS,sort=False).agg(
      open_days=("day","size"),final_active=("active","last"),active_store_days=("active","sum"),
      governed=("governed","sum"),missed_local=("missed_local","sum"),
      support_requests=("support_requests","sum"),support_timely=("support_timely","sum"),
      all_requests=("all_requests","sum"),wait_sum=("wait_sum","sum"),max_wait=("wait_max","max"),
      wrong_candidate=("wrong_candidate","sum"),unreviewed_wrong=("unreviewed_wrong","sum"),
      unflagged_wrong=("unflagged_wrong","sum"),corrected=("corrected","sum"),
      harmful_change=("harmful_change","sum"),active_executed_wrong=("active_executed_wrong","sum"),
      executed_wrong=("executed_wrong","sum"),severe_unresolved=("severe_unresolved","sum"),
      severe_unreviewed_executed=("severe_unreviewed_executed","sum"),demand=("demand","sum"),
      served=("served","sum"),shortage=("shortage","sum"),surplus=("surplus","sum"),
      recovered=("recovered","sum"),discarded=("discarded","sum"),delivered=("delivered","sum"),
      operation_unserved=("operation_unserved","sum"),total_cost=("total_cost","sum"),
      failure_cost=("failure_cost","sum"),support_cost=("support_cost","sum")).reset_index()
    def div(a,b):
        return a/b.replace(0,np.nan)
    totals["governed_rate"]=div(totals.governed,totals.active_store_days)
    totals["local_miss_rate"]=div(totals.missed_local,totals.active_store_days)
    totals["support_timely_rate"]=div(totals.support_timely,totals.support_requests)
    totals["average_queue_wait_min"]=div(totals.wait_sum,totals.all_requests)
    totals["candidate_error_rate"]=div(totals.wrong_candidate,totals.active_store_days)
    totals["unreviewed_wrong_rate"]=div(totals.unreviewed_wrong,totals.wrong_candidate)
    totals["active_decision_error_rate"]=div(totals.active_executed_wrong,totals.active_store_days)
    totals["network_decision_error_rate"]=totals.executed_wrong/(totals.open_days*500)
    totals["fulfillment_rate"]=div(totals.served,totals.demand)
    totals["discard_rate"]=div(totals.discarded,totals.delivered)
    base=totals.query("experiment=='core' and rollout=='none'")[["scenario","seed","total_cost","failure_cost"]].rename(columns={"total_cost":"non_ai_total_cost","failure_cost":"non_ai_failure_cost"})
    totals=totals.merge(base,on=["scenario","seed"],how="left",validate="many_to_one")
    totals["net_savings_vs_non_ai"]=totals.non_ai_total_cost-totals.total_cost
    totals["failure_cost_change_vs_non_ai"]=totals.failure_cost-totals.non_ai_failure_cost
    return totals

def charts(d,s,out):
    core=s.query("experiment=='core'")
    colors={"none":"#718096","direct":"#D97706","fixed":"#2563EB","adaptive":"#047857"}
    fig,axs=plt.subplots(1,2,figsize=(11,4.8))
    for r,c in colors.items():
        q=d.query("experiment=='core' and scenario=='baseline' and rollout==@r").groupby("day").active.mean()
        axs[0].step(q.index,q,where="post",label=r,color=c)
    axs[0].set(title="AI rollout trajectories | baseline",xlabel="Calendar day",ylabel="Active AI stores",ylim=(0,520))
    axs[0].legend(frameon=False)
    piv=core.groupby(["scenario","rollout"]).failure_cost.mean().unstack().reindex(columns=list(colors))
    piv.plot.bar(ax=axs[1],color=list(colors.values()),legend=False)
    axs[1].set(title="Illustrative failure costs",ylabel="Synthetic cost units",xlabel="")
    axs[1].tick_params(axis="x",rotation=25)
    fig.suptitle("Beyond Pilots | synthetic prototype — not empirical findings",fontsize=13,fontweight="bold")
    fig.tight_layout(); fig.savefig(out/"rollout_and_cost.png",dpi=160,bbox_inches="tight"); plt.close(fig)
    f=s.query("experiment=='factorial'").groupby(["scenario","governance","technology"]).active_decision_error_rate.mean().reset_index()
    fig,ax=plt.subplots(figsize=(8,4.4))
    f["arm"]=f.governance+" / "+f.technology
    f.pivot(index="arm",columns="scenario",values="active_decision_error_rate").mul(100).plot.bar(ax=ax,color=["#2563EB","#D97706"])
    ax.set(ylabel="Active decisions outside tolerance (%)",xlabel="",title="H3/H4 | assumed governance and technology factors")
    ax.tick_params(axis="x",rotation=20); fig.tight_layout(); fig.savefig(out/"governance_technology.png",dpi=160,bbox_inches="tight");plt.close(fig)

def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("--replicates",type=int,default=3,help="Stochastic seeds conditional on same input dataset")
    parser.add_argument("--quick",action="store_true",help="Only two of six core scenarios")
    parser.add_argument("--out",type=Path,default=Path("simulation_results"))
    args=parser.parse_args()
    if not 1<=args.replicates<=100: parser.error("replicates must be 1–100")
    root=Path(__file__).resolve().parent; out=args.out.resolve(); out.mkdir(parents=True,exist_ok=True)
    data=InputData(root); arms=arms_for(data,args.quick)
    daily=[]; gates=[]; details=[]; tickets=[]; params=[]
    start=time.monotonic()
    for n in range(args.replicates):
        seed=20261206+n
        for i,arm in enumerate(arms):
            p=variables(data,arm)
            detail=n==0 and arm.experiment=="core" and arm.rollout=="direct" and arm.scenario in ("baseline","compound_stress")
            x,g,z,t=simulate(data,arm,seed,p,detail)
            daily.append(x); gates.append(g)
            if detail: details.append(z); tickets.append(t)
            if n==0: params.append(asdict(arm)|asdict(p))
        print(f"Replicate {n+1}/{args.replicates} completed ({len(arms)} arms)",flush=True)
    d=pd.concat(daily,ignore_index=True); g=pd.concat([x for x in gates if not x.empty],ignore_index=True)
    s=summary(d)
    assert len(s)==len(arms)*args.replicates
    assert (s.severe_unreviewed_executed==0).all()
    assert (s.delivered==s.served+s.recovered+s.discarded).all()
    assert (s.demand==s.served+s.shortage).all()
    d.to_csv(out/"daily_network.csv",index=False); g.to_csv(out/"rollout_gates.csv",index=False)
    s.to_csv(out/"run_summary.csv",index=False); pd.DataFrame(params).to_csv(out/"parameter_register.csv",index=False)
    # Run-level uncertainty across seeds, not store-day pseudo-replication.
    metrics=["final_active","active_store_days","governed_rate","local_miss_rate","support_timely_rate","average_queue_wait_min","active_decision_error_rate","network_decision_error_rate","fulfillment_rate","discard_rate","failure_cost","total_cost","net_savings_vs_non_ai","operation_unserved"]
    agg=s.groupby(KEYS[:-1],dropna=False)[metrics].agg(["mean","std","min","max"])
    agg.columns=["_".join(x) for x in agg.columns]; agg.reset_index().to_csv(out/"across_seed_summary.csv",index=False)
    z=pd.concat(details,ignore_index=True); t=pd.concat(tickets,ignore_index=True)
    z.to_csv(out/"store_day_examples.csv.gz",index=False,compression={"method":"gzip","mtime":0})
    t.to_csv(out/"support_ticket_examples.csv",index=False)
    # H1/H2 descriptive cases in selected detailed arms; no regression or p-values.
    zz=z[z.active].copy()
    zz["pressure_band"]=pd.cut(zz.expected_pressure,[-np.inf,.8,1,1.25,np.inf],labels=["<=0.8","0.8–1","1–1.25",">1.25"]).astype(object).fillna("zero_staff")
    a=zz.groupby(["scenario","pressure_band"],observed=True).agg(n=("active","size"),local_review_rate=("local_review","mean"),governed_rate=("governed","mean"),executed_error_rate=("executed_wrong","mean")).reset_index()
    a.to_csv(out/"h1_pressure_summary.csv",index=False)
    zz.groupby(["scenario","governed"],observed=True).agg(n=("active","size"),candidate_errors=("wrong_candidate","sum"),executed_errors=("executed_wrong","sum"),corrected=("corrected","sum"),harmful_changes=("harmful_change","sum")).reset_index().to_csv(out/"h2_review_summary.csv",index=False)
    zz.groupby(["scenario","executed_wrong"],observed=True).agg(n=("active","size"),demand=("actual_demand","sum"),served=("served","sum"),shortage=("shortage","sum"),surplus=("surplus","sum"),recovered=("recovered","sum"),discarded=("discarded","sum"),failure_cost=("failure_cost","sum")).reset_index().to_csv(out/"h6_resource_summary.csv",index=False)
    t["concurrency_band"]=pd.cut(t.concurrent_prior_requests,[-1,0,2,5,np.inf],labels=["0","1–2","3–5","6+"])
    t.groupby(["scenario","kind","concurrency_band"],observed=True).agg(n=("wait_min","size"),mean_wait=("wait_min","mean"),max_wait=("wait_min","max"),linked_timely_rate=("linked_timely","mean")).reset_index().to_csv(out/"h5_queue_summary.csv",index=False)
    charts(d,s,out)
    meta=dict(python=platform.python_version(),numpy=np.__version__,pandas=pd.__version__,replicates=args.replicates,arms_per_seed=len(arms),quick=args.quick,
        input_sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(root.glob("*.csv"))},
        seeds=list(range(20261206,20261206+args.replicates)),
        warning="Synthetic inputs fixed across seeds; no empirical inference. Detail examples cover direct baseline and compound stress, first seed only.")
    (out/"run_manifest.json").write_text(json.dumps(meta,indent=2))
    print(f"SIMULATION COMPLETE: {len(s)} runs, {len(d):,} daily network records.")
    print(f"Outputs: {out} | {time.monotonic()-start:.1f} seconds")
    print("Synthetic outputs only; no hypotheses empirically validated.")

if __name__=="__main__":
    main()
