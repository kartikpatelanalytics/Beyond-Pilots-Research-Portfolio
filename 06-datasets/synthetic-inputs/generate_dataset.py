"""Beyond Pilots v1: reproducible inputs, not simulated outcomes.
Run: python generate_dataset.py --source-dir /path/to/three/downloads --out-dir /path/to/output
Python 3.11+, pandas, numpy, openpyxl. No internet needed.
"""
import argparse, hashlib, io, json, zipfile
from pathlib import Path
import numpy as np
import pandas as pd

SEED = 20261206
N_STORES = 500
START = pd.Timestamp("2027-01-01")
END = pd.Timestamp("2027-12-31")
WARMUP = 56
DAYS = pd.date_range(START - pd.Timedelta(days=WARMUP), END)
SRC = {
    "attendance": "Data of guest attendance in Swedish public catering from 2010 to 2020.zip",
    "incidents": "incident+management+process+enriched+event+log.zip",
    "waste": "Food waste data school Finland 2024-2025.xlsx",
}

def sha(p):
    with open(p, 'rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

def calibrate(src):
    frames, audit = [], {}
    with zipfile.ZipFile(src / SRC["attendance"]) as z:
        for file, sector in [("SchoolData.xlsx","school"),("PreschoolData.xlsx","preschool")]:
            d = pd.read_excel(io.BytesIO(z.read(next(n for n in z.namelist() if n.endswith("/"+file)))))
            d["Total"] = pd.to_numeric(d.Total, errors="coerce")
            d["Date"] = pd.to_datetime(d.Date, errors="coerce")
            k = ["Organization", "CanteenCode", "Date"]
            # Collapse same-day identical totals. Quarantine mutually inconsistent totals.
            g = d.groupby(k, dropna=False).Total.agg(["nunique","first"])
            audit[sector] = {"raw_rows":len(d),"missing_total_rows":int(d.Total.isna().sum()),
                "extra_site_date_keys":int(d.duplicated(k).sum()),
                "conflicting_site_dates":int((g["nunique"]>1).sum())}
            a = g.loc[g["nunique"]==1,"first"].reset_index(name="attendance")
            a = a[(a.Date < "2020-01-01") & (a.Date.dt.dayofweek < 5) & (a.attendance>0)].copy()
            a["weekday"] = a.Date.dt.dayofweek
            a["sector"] = sector
            frames.append(a)
            audit[sector]["usable_pre2020_positive_weekday_site_days"] = len(a)
    a = pd.concat(frames,ignore_index=True)
    profiles, residuals = {}, {}
    for sector, group in a.groupby("sector"):
        profiles[sector] = []
        for (_, _), s in group.groupby(["Organization","CanteenCode"]):
            wd = s.groupby("weekday").attendance.agg(["median","count"]).reindex(range(5))
            if len(s)<30 or wd["count"].fillna(0).min()<5: continue
            base = float(s.attendance.median())
            weekday = wd["median"].to_numpy(dtype=float)/base
            r = s.attendance.to_numpy()/(base*weekday[s.weekday.to_numpy()])
            profiles[sector].append((base,weekday,r))
        # Only empirical ratios, no individual records released.
        residuals[sector] = np.concatenate([p[2] for p in profiles[sector]])
        lo,hi = np.quantile(residuals[sector],[.01,.99])
        residuals[sector] = np.clip(residuals[sector],lo,hi)
        audit[sector]["eligible_source_profiles"]=len(profiles[sector])
        audit[sector]["pooled_ratio_clip_p01_p99"]=[float(lo),float(hi)]
        audit[sector]["observed_median_attendance_quantiles"]={str(q):float(np.quantile([p[0] for p in profiles[sector]],q)) for q in [0,.25,.5,.75,1]}
    with zipfile.ZipFile(src/SRC["incidents"]) as z:
        d=pd.read_csv(z.open(z.namelist()[0]),usecols=["number","opened_at","sys_updated_at","sys_mod_count","priority","resolved_at"],na_values=["?"])
    for c in ["opened_at","sys_updated_at","resolved_at"]:
        d[c]=pd.to_datetime(d[c],format="%d/%m/%Y %H:%M",errors="coerce")
    first=d.sort_values(["number","sys_updated_at","sys_mod_count"]).drop_duplicates("number")
    last=d.sort_values(["number","sys_updated_at","sys_mod_count"]).drop_duplicates("number",keep="last")
    hour=first.opened_at.dt.hour.value_counts().reindex(range(24),fill_value=0)
    # Retain only arrivals in illustrative opening hours 08:00–16:00.
    hour=hour.loc[8:15]; hour_prob=(hour/hour.sum()).to_numpy()
    priority=first.priority.value_counts().sort_index(); prior_prob=(priority/priority.sum()).to_numpy()
    elapsed=(last.resolved_at-last.opened_at).dt.total_seconds()/3600
    audit["incident_proxy"]={"event_rows":len(d),"unique_incidents":len(first),
        "opening_hour_08_15_counts":{str(k):int(v) for k,v in hour.items()},
        "opening_priority_counts":{str(k):int(v) for k,v in priority.items()},
        "valid_nonnegative_resolution_intervals":int(elapsed.ge(0).sum()),
        "median_elapsed_resolution_hours":float(elapsed[elapsed.ge(0)].median()),
        "warning":"Elapsed resolution is not service effort. Transfer timing/priority distributions only as sensitivity proxies."}
    w=pd.read_excel(src/SRC["waste"])
    complete=w[["KSW kg","PW kg","PW g","DINERS","PW/g/diner","KSW/g/diner"]].notna().all(axis=1)
    consistent=np.isclose(w["PW kg"]*1000,w["PW g"],atol=.01)&np.isclose(w["PW kg"]*1000/w.DINERS,w["PW/g/diner"],atol=.01)&np.isclose(w["KSW kg"]*1000/w.DINERS,w["KSW/g/diner"],atol=.01)
    clean=w[complete & consistent & w.DINERS.gt(0)].copy()
    audit["waste_benchmark"]={"raw_days":len(w),"complete_consistent_days":len(clean),
        "excluded_incomplete_days":int((~complete).sum()),
        "excluded_discrepant_complete_days":int((complete & ~consistent).sum()),
        "diners":int(clean.DINERS.sum()),
        "kitchen_serving_kg_per_100_diners":float(clean["KSW kg"].sum()/clean.DINERS.sum()*100),
        "plate_kg_per_100_diners":float(clean["PW kg"].sum()/clean.DINERS.sum()*100),
        "warning":"Separate school, different context. Benchmarks only; waste outcomes generated by later inventory model. No circular recovery evidence."}
    audit["sources"]={
      "attendance":{"citation":"Malefors & Eriksson (2021), v2","doi":"10.17632/4zr5dwnbbv.2","license":"CC BY-NC 3.0"},
      "incidents":{"citation":"Amaral, Fantinato & Peres (2018), UCI","doi":"10.24432/C57S4H","license":"CC BY 4.0"},
      "waste":{"citation":"Kuusisto, Latva & Wilén (2026), v1","doi":"10.5281/zenodo.20825233","license":"CC BY 4.0"}}
    for k,n in SRC.items(): audit["sources"][k].update(filename=n,sha256=sha(src/n))
    return profiles,residuals,hour_prob,priority.index.tolist(),prior_prob,audit

def generate(src,out,seed=SEED):
    out.mkdir(parents=True,exist_ok=True)
    profiles,residuals,hour_prob,priority_labels,priority_prob,audit=calibrate(src)
    # Independent stable streams for different processes; preserve same inputs across policies.
    r_profile,r_demand,r_shared,r_staff,r_event=[np.random.default_rng(s) for s in np.random.SeedSequence(seed).spawn(5)]
    order=r_profile.permutation(N_STORES)+1
    pool=r_profile.integers(1,6,size=N_STORES)
    sectors=sorted(profiles)
    # Reference mixture = eligible site frequencies, not population prevalence.
    weights=np.array([len(profiles[s]) for s in sectors]); weights=weights/weights.sum()
    stores=[]; daily=[]
    shared=np.clip(r_shared.normal(1,.05,len(DAYS)),.8,1.2)
    weekdays=DAYS.dayofweek.to_numpy()
    active=weekdays<5
    day_ix=(DAYS-START).days.to_numpy()
    calendar=pd.DataFrame({"date":DAYS.strftime("%Y-%m-%d"),"day_index":day_ix,"day_of_week":weekdays,
       "phase":np.where(day_ix<0,"warmup","experiment"),"open_day":active.astype(int),
       "common_demand_factor":np.where(active,shared,0).round(6)})
    for i in range(N_STORES):
        sector=r_profile.choice(sectors,p=weights)
        base,wd,_=profiles[sector][r_profile.integers(len(profiles[sector]))]
        size=max(1,round(base*r_profile.uniform(.95,1.05)))
        sid=f"V{i+1:04d}"
        # All staffing and time values deliberately assumed; not derived from diners' staff counts.
        workers=max(2, int(np.ceil(size/60))+1)
        managers=1 if size<250 else 2
        review_min=int(r_profile.integers(30,91))
        skill=round(float(r_profile.uniform(.65,.95)),4)
        stores.append({"store_id":sid,"reference_sector":sector,"pool_id":f"P{pool[i]:02d}","rollout_rank":int(order[i]),
            "baseline_meals":size,"scheduled_operational_staff":workers,"scheduled_managers":managers,
            "review_minutes_per_manager_nominal":review_min,"manager_skill_assumption":skill,
            **{f"weekday_multiplier_{j}":round(float(wd[j]),6) for j in range(5)}})
        day_base=np.array([size*wd[min(j,4)] for j in weekdays])
        residual=r_demand.choice(residuals[sector],size=len(DAYS),replace=True)
        demand=np.where(active,np.maximum(1,np.rint(day_base*residual*shared)),0).astype(int)
        # Scheduled frontline hours are not governance resource; manager time accounted separately.
        available=np.where(active,r_staff.binomial(workers,.95,len(DAYS)),0)
        mgr=np.where(active,r_staff.binomial(managers,.95,len(DAYS)),0)
        u_inc=r_event.random(len(DAYS));u_pri=r_event.random(len(DAYS));u_hour=r_event.random(len(DAYS));u_supply=r_event.random(len(DAYS))
        # Common uniforms support comparisons across altered event intensities.
        daily.append(pd.DataFrame({"store_id":sid,"date":calendar.date,
            "potential_meal_demand":demand,"frontline_staff_present":available,"managers_present":mgr,
            "frontline_staff_minutes":available*480,"manager_shift_minutes":mgr*480,
            "nominal_review_minutes_available":mgr*review_min,
            "u_external_incident":u_inc.round(10),"u_incident_priority":u_pri.round(10),
            "u_incident_hour":u_hour.round(10),"u_supplier_disruption":u_supply.round(10)}))
    stores=pd.DataFrame(stores); days=pd.concat(daily,ignore_index=True)
    # This schedule defines potential inputs, not actual AI activation or scale decisions.
    scenarios=pd.DataFrame([
        ["baseline",0,364,1.,1.,1.,1.],
        ["demand_peak",90,103,1.30,1.,1.,1.],
        ["staff_shortage",90,103,1.,.75,1.,1.],
        ["support_burst",90,103,1.,1.,4.,1.],
        ["supplier_disruption",90,103,1.,1.,1.,3.],
        ["compound_stress",90,103,1.30,.75,4.,3.]],
        columns=["scenario","start_day_inclusive","end_day_inclusive","demand_multiplier","staff_availability_multiplier","external_incident_probability_multiplier","supplier_disruption_probability_multiplier"])
    params=pd.DataFrame([
       ["external_incident_probability_per_open_store_day",.03,.005,.10,"assumed; proxy timing/priority only"],
       ["supplier_disruption_probability_per_open_store_day",.01,.001,.05,"assumed"],
       ["frontline_shift_minutes",480,360,600,"assumed"],
       ["manager_shift_minutes",480,360,600,"assumed"],
       ["staff_attendance_probability",.95,.85,.99,"assumed"],
       ["common_demand_factor_sd",.05,0,.15,"assumed; independent of policy"],
       ["central_specialists_per_pool",2,1,6,"assumed; compare resource-matched policies"],
       ["central_productive_minutes_per_specialist",360,240,420,"assumed"],
       ["central_service_effort_minutes",20,5,60,"assumed; not UCI elapsed resolution"],
       ["review_effort_minutes",10,5,30,"assumed"],
       ["review_deadline_minutes",60,15,120,"assumed; not validated safety threshold"],
       ["rollout_fixed_stage_interval_days",28,14,56,"assumed"]],
       columns=["parameter","baseline","sensitivity_low","sensitivity_high","provenance"])
    pools=pd.DataFrame({"pool_id":[f"P{j:02d}" for j in range(1,6)],"nominal_specialists":2,"productive_minutes_per_specialist":360})
    ip=pd.DataFrame({"priority":priority_labels,"probability":priority_prob})
    hp=pd.DataFrame({"hour_local":range(8,16),"probability":hour_prob})
    # Exact checks, performed before writing.
    assert len(stores)==N_STORES and stores.store_id.is_unique and set(stores.rollout_rank)==set(range(1,N_STORES+1))
    assert len(days)==N_STORES*len(DAYS) and not days.duplicated(["store_id","date"]).any()
    assert days.store_id.isin(stores.store_id).all() and stores.pool_id.isin(pools.pool_id).all()
    assert not days.isna().any().any() and not stores.isna().any().any()
    assert (days.select_dtypes("number")>=0).all().all()
    joined=days.merge(calendar[["date","open_day"]],on="date",validate="many_to_one").merge(stores[["store_id","scheduled_operational_staff","scheduled_managers"]],on="store_id",validate="many_to_one")
    closed=joined.open_day.eq(0)
    zero_cols=["potential_meal_demand","frontline_staff_present","managers_present","frontline_staff_minutes","manager_shift_minutes","nominal_review_minutes_available"]
    assert (joined.loc[closed,zero_cols]==0).all().all()
    assert joined.frontline_staff_present.le(joined.scheduled_operational_staff).all()
    assert joined.managers_present.le(joined.scheduled_managers).all()
    assert joined.nominal_review_minutes_available.le(joined.manager_shift_minutes).all()
    assert np.isclose(ip.probability.sum(),1) and np.isclose(hp.probability.sum(),1)
    assert (days.filter(regex="^u_")<1).all().all()
    active_rows=joined[~closed]
    p=active_rows.potential_meal_demand
    qa={"seed":seed,"stores":len(stores),"calendar_days":len(calendar),"warmup_calendar_days":WARMUP,
        "experiment_calendar_days":365,"store_day_rows":len(days),"open_store_day_rows":len(active_rows),
        "experiment_open_days":int((calendar.open_day.eq(1)&calendar.phase.eq("experiment")).sum()),
        "store_sector_counts":stores.reference_sector.value_counts().to_dict(),
        "synthetic_open_day_demand_quantiles":{str(q):float(p.quantile(q)) for q in [0,.25,.5,.75,.95,1]},
        "zero_frontline_staff_open_days":int(active_rows.frontline_staff_present.eq(0).sum()),
        "zero_manager_open_days":int(active_rows.managers_present.eq(0).sum()),
        "validation":"All structural and bound assertions passed. Not empirical validation."}
    tables={"stores":stores,"store_days":days,"calendar":calendar,"support_pools":pools,"stress_scenarios":scenarios,"assumptions":params,"incident_priority_proxy":ip,"incident_hour_proxy":hp}
    for name,df in tables.items(): df.to_csv(out/(name+".csv"),index=False)
    for name,obj in [("calibration",audit),("quality_checks",qa)]:
        (out/(name+".json")).write_text(json.dumps(obj,indent=2,default=lambda o:o.item() if hasattr(o,"item") else str(o))+"\n")
    print(json.dumps(qa,indent=2))
    return qa

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--source-dir",type=Path,required=True)
    p.add_argument("--out-dir",type=Path,required=True)
    p.add_argument("--seed",type=int,default=SEED)
    args=p.parse_args()
    generate(args.source_dir,args.out_dir,args.seed)
