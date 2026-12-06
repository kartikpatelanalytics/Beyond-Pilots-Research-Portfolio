"""Beyond Pilots Steps 3-12. Exploratory simulation analysis, NOT field inference.
Usage: python analyse_subproject4.py /path/to/final_simulation.zip --out results
Requires pandas, numpy, matplotlib. All rates from counts; paired seed contrasts.
"""
import argparse, hashlib, json, math, platform, zipfile
from pathlib import Path, PurePosixPath
import pandas as pd
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

KEY=['experiment','scenario','rollout','governance','technology','support_multiplier','recovery_multiplier','seed']
SCENS=['baseline','demand_peak','staff_shortage','support_burst','supplier_disruption','compound_stress']
POL=['none','direct','fixed','adaptive']
COL={'none':'#64748b','direct':'#b45309','fixed':'#2563eb','adaptive':'#047857'}
def div(a,b): return a/b.replace(0,np.nan)
def rate(a,b): return 100*a/b if b else np.nan
def summarize(x):
    x=pd.Series(x).dropna(); n=len(x)
    return dict(n=n,mean=x.mean(),sd=x.std(ddof=1),median=x.median(),min=x.min(),max=x.max(),q25=x.quantile(.25),q75=x.quantile(.75),negative=int((x<0).sum()),zero=int((x==0).sum()),positive=int((x>0).sum()),mcse=x.std(ddof=1)/np.sqrt(n) if n>1 else np.nan)
def stats_long(df,groups,metrics):
    rows=[]
    for key,g in df.groupby(groups,dropna=False,sort=False):
        if not isinstance(key,tuple):key=(key,)
        for m in metrics:rows.append(dict(zip(groups,key))|{'metric':m}|summarize(g[m]))
    return pd.DataFrame(rows)
def add_metrics(r):
    r=r.copy()
    r['local_miss_pp']=100*div(r.missed_local,r.active_store_days)
    r['ungoverned_pp']=100*(1-div(r.governed,r.active_store_days))
    r['active_error_pp']=100*div(r.active_executed_wrong,r.active_store_days)
    r['candidate_error_pp']=100*div(r.wrong_candidate,r.active_store_days)
    r['network_error_pp']=100*div(r.executed_wrong,500*r.open_days)
    r['unreviewed_wrong_pp']=100*div(r.unreviewed_wrong,r.wrong_candidate)
    r['unflagged_wrong_pp']=100*div(r.unflagged_wrong,r.wrong_candidate)
    r['net_improvement_pp']=100*div(r.wrong_candidate-r.active_executed_wrong,r.active_store_days)
    r['switch_net_pp']=100*div(r.corrected-r.harmful_change,r.active_store_days)
    r['blocked_residual']=r.wrong_candidate-r.active_executed_wrong-r.corrected+r.harmful_change
    r['linked_timely_pp']=100*div(r.support_timely,r.support_requests)
    r['all_wait_min']=div(r.wait_sum,r.all_requests)
    r['fulfilment_pp']=100*div(r.served,r.demand)
    r['discard_per100_served']=100*div(r.discarded,r.served)
    r['recovery_pp']=100*div(r.recovered,r.surplus)
    r['unserved_ops_per_site_day']=div(r.operation_unserved,500*r.open_days)
    r['cost_per_site_day']=div(r.total_cost,500*r.open_days)
    if 'non_ai_failure_cost' in r:
        r['incremental_failure_per_ai_day']=div(r.failure_cost-r.non_ai_failure_cost,r.active_store_days)
    return r
def aggregate_days(d,keys=KEY):
    counts=['governed','missed_local','support_requests','support_timely','all_requests','wait_sum','wrong_candidate','unreviewed_wrong','unflagged_wrong','corrected','harmful_change','active_executed_wrong','executed_wrong','severe_unresolved','severe_unreviewed_executed','demand','served','shortage','surplus','recovered','discarded','delivered','operation_unserved','total_cost','failure_cost','support_cost','active','active_demand','active_served']
    g=d.groupby(keys,sort=False,dropna=False)
    q=g[counts].sum().rename(columns={'active':'active_store_days'}).reset_index()
    q=q.merge(g.size().rename('open_days').reset_index(),on=keys,validate='one_to_one')
    return add_metrics(q)
def pairs(df,matching,factor,left,right,metrics,label,window):
    a=df[df[factor]==left].set_index(matching); b=df[df[factor]==right].set_index(matching)
    assert a.index.is_unique and b.index.is_unique and set(a.index)==set(b.index),(label,window)
    b=b.reindex(a.index)
    rows=[]
    for m in metrics:
        for k,l,r in zip(a.index,a[m],b[m]):
            k=k if isinstance(k,tuple) else (k,)
            rows.append(dict(zip(matching,k))|dict(contrast=label,window=window,metric=m,left=l,right=r,difference=l-r))
    return pd.DataFrame(rows)
def grouped_diffs(x,groups):
    rows=[]
    for k,g in x.groupby(groups,dropna=False,sort=False):
        if not isinstance(k,tuple): k=(k,)
        rows.append(dict(zip(groups,k))|summarize(g.difference))
    return pd.DataFrame(rows).rename(columns={'mean':'mean_difference','sd':'sd_difference','mcse':'mcse_mean_difference'})
def main():
    ap=argparse.ArgumentParser();ap.add_argument('archive');ap.add_argument('--out',default='results');a=ap.parse_args()
    root=Path(a.out); out=root/'outputs'; figs=root/'figures'; out.mkdir(parents=True,exist_ok=True);figs.mkdir(parents=True,exist_ok=True)
    def save(name,d):d.to_csv(out/(name+'.csv'),index=False)
    with zipfile.ZipFile(a.archive) as z:
        def read(n):
            names=[m for m in z.namelist() if not m.startswith('__MACOSX/') and PurePosixPath(m).name==n]
            assert len(names)==1,n
            return pd.read_csv(z.open(names[0]),compression='gzip' if n.endswith('.gz') else None)
        r=add_metrics(read('run_summary.csv')); d=read('daily_network.csv'); s=read('store_day_examples.csv.gz'); t=read('support_ticket_examples.csv'); g=read('rollout_gates.csv')
    assert len(r)==108 and len(d)==28188 and not r.duplicated(KEY).any() and not d.duplicated(KEY+['day']).any()
    assert set(r.seed)=={20261206,20261207,20261208}
    core=r.query("experiment=='core'").copy(); fac=r.query("experiment=='factorial'").copy(); cd=d.query("experiment=='core'").copy(); fd=d.query("experiment=='factorial'").copy()
    target=d[d.active.eq(500)].groupby(KEY).day.min().rename('target_day').reset_index()
    r=r.merge(target,on=KEY,how='left',validate='one_to_one');core=r.query("experiment=='core'").copy();fac=r.query("experiment=='factorial'").copy()
    core['target_reached']=core.target_day.notna(); r['target_reached']=r.target_day.notna()
    assert len(core)==72 and len(fac)==24 and set(core.scenario)==set(SCENS)
    assert core.groupby(['scenario','rollout']).size().eq(3).all() and fac.groupby(['scenario','governance','technology']).size().eq(3).all()
    metrics=['active_store_days','target_day','final_active','local_miss_pp','ungoverned_pp','candidate_error_pp','active_error_pp','network_error_pp','linked_timely_pp','all_wait_min','fulfilment_pp','discard_per100_served','recovery_pp','failure_cost','total_cost','unserved_ops_per_site_day','incremental_failure_per_ai_day','net_savings_vs_non_ai']
    # Step 3: descriptive overview, three observations per cell, outlier diagnostics not exclusion.
    save('03_run_metrics',r)
    save('03_core_descriptive',stats_long(core,['scenario','rollout'],metrics))
    save('03_factorial_descriptive',stats_long(fac,['scenario','governance','technology'],metrics))
    phase=np.select([cd.day<90,cd.day<=103],['pre_stress','stress'],default='post_stress')
    phase_runs=aggregate_days(cd.assign(phase=phase),KEY+['phase'])
    save('03_phase_metrics',phase_runs)
    dd=cd.copy();dd['network_error_pp']=100*dd.executed_wrong/500;dd['fulfilment_pp']=100*div(dd.served,dd.demand);dd['local_miss_pp']=100*div(dd.missed_local,dd.active);dd['all_wait_min']=div(dd.wait_sum,dd.all_requests)
    daily_metrics=['network_error_pp','fulfilment_pp','local_miss_pp','all_wait_min','failure_cost']
    extremes=[]
    for key,q in dd.groupby(['scenario','rollout','seed']):
        for m in daily_metrics:
            v=q[m].dropna()
            if not len(v):continue
            q1,q3=v.quantile([.25,.75]);iqr=q3-q1;mask=(q[m]<q1-1.5*iqr)|(q[m]>q3+1.5*iqr)
            extremes.append(dict(zip(['scenario','rollout','seed'],key))|{'metric':m,'n':len(v),'median':v.median(),'q25':q1,'q75':q3,'min':v.min(),'max':v.max(),'flagged_iqr':int(mask.sum()),'zero_iqr':bool(iqr==0),'day_min':int(q.loc[q[m].idxmin(),'day']),'day_max':int(q.loc[q[m].idxmax(),'day'])})
    save('03_daily_distribution_diagnostics',pd.DataFrame(extremes))
    corr=[]
    # daily within-run rank associations; do not pool runs for pseudo-replication.
    for key,q in dd.query("rollout=='direct'").groupby(['scenario','seed']):
        for m1,m2 in [('local_miss_pp','network_error_pp'),('network_error_pp','fulfilment_pp'),('all_wait_min','local_miss_pp'),('network_error_pp','failure_cost')]:
            z=q[[m1,m2]].dropna()
            corr.append(dict(scenario=key[0],seed=key[1],x=m1,y=m2,n=len(z),spearman=z[m1].corr(z[m2],method='spearman')))
    save('03_within_run_rank_associations',pd.DataFrame(corr))
    # Steps 4 H1/H2
    st=s[s.active].copy(); st['pressure_band']=pd.cut(st.expected_pressure,[-np.inf,.8,1,1.25,np.inf],labels=['<=0.8','0.8–1','1–1.25','>1.25']).astype(object).fillna('zero_staff')
    st['pressure_trigger']=np.where(st.staff.eq(0),'zero_staff',np.where(st.expected_pressure>=1,'>=1','<1'))
    st['load_ratio']=div(st.operation_requested+10,st.review_budget)
    st['load_band']=np.where(st.review_budget.eq(0),'zero_budget',np.where(st.load_ratio>1,'>1','<=1'))
    def pressure_table(group):
        rows=[]
        for k,q in st.groupby(group,observed=True,dropna=False):
            k=k if isinstance(k,tuple) else (k,)
            rows.append(dict(zip(group,k))|dict(n=len(q),local_misses=int((~q.local_review).sum()),ungoverned=int((~q.governed).sum()),local_miss_pp=100*(~q.local_review).mean(),ungoverned_pp=100*(~q.governed).mean(),mean_competing_minutes=q.operation_requested.mean(),mean_budget=q.review_budget.mean(),mean_unserved_minutes=q.operation_unserved.mean()))
        return pd.DataFrame(rows)
    save('04_H1_pressure',pressure_table(['scenario','pressure_band']))
    save('04_H1_trigger_flag_budget',pressure_table(['scenario','pressure_trigger','flagged','managers']))
    save('04_H1_load',pressure_table(['scenario','load_band']))
    cstress=aggregate_days(cd[cd.day.between(90,103)]); cpre=aggregate_days(cd[cd.day<90])
    h1=[]
    for w,tab in [('stress_90_103',cstress),('pre_90',cpre),('whole',core)]:
        q=tab[tab.rollout.eq('direct')]
        for sc in SCENS[1:]:h1.append(pairs(q,['seed'],'scenario',sc,'baseline',['local_miss_pp','ungoverned_pp','unserved_ops_per_site_day'],sc+'-baseline',w))
    h1=pd.concat(h1,ignore_index=True);save('04_H1_stress_pairs',h1);save('04_H1_stress_summary',grouped_diffs(h1,['window','contrast','metric']))
    h2=[]
    for sc,q in st.groupby('scenario'):
        for status,qq in [('all',q),('governed',q[q.governed]),('ungoverned',q[~q.governed])]:
            n=len(qq);wrong=int(qq.wrong_candidate.sum()); ex=int(qq.executed_wrong.sum())
            h2.append({'scenario':sc,'governance_status':status,'active':n,'wrong_candidate':wrong,'executed_wrong':ex,'unreviewed_wrong':int(qq.unreviewed_wrong.sum()),'unflagged_wrong':int(qq.unflagged_wrong.sum()),'unreviewed_wrong_executed':int((qq.wrong_candidate&~qq.governed&qq.candidate_executed).sum()),'corrected':int(qq.corrected.sum()),'harmful':int(qq.harmful_change.sum()),'blocked':int(qq.blocked.sum()),'candidate_error_pp':rate(wrong,n),'executed_error_pp':rate(ex,n),'unreviewed_wrong_pp':rate(qq.unreviewed_wrong.sum(),wrong),'unflagged_wrong_pp':rate(qq.unflagged_wrong.sum(),wrong),'net_improvement_pp':rate(wrong-ex,n)})
    save('04_H2_detail',pd.DataFrame(h2))
    st['action']=np.select([st.changed,st.blocked],['switch','blocked_fallback'],default='unchanged')
    save('04_H2_transitions',st.groupby(['scenario','action','wrong_candidate','executed_wrong']).size().rename('n').reset_index())
    save('04_H2_run_decomposition',r[KEY+['active_store_days','wrong_candidate','active_executed_wrong','corrected','harmful_change','severe_unresolved','blocked_residual','candidate_error_pp','active_error_pp','net_improvement_pp','switch_net_pp','unreviewed_wrong_pp','unflagged_wrong_pp']])
    # Step 5 H3 and H4: complete factorial paired contrasts, absolute risk scale.
    fstress=aggregate_days(fd[fd.day.between(90,103)])
    h3=[];h4=[];simple=[]
    fm=['local_miss_pp','ungoverned_pp','active_error_pp','unserved_ops_per_site_day','candidate_error_pp']
    for w,tab in [('whole',fac),('stress_90_103',fstress)]:
        for (seed,tech),q in tab.groupby(['seed','technology']):
            p=q.set_index(['governance','scenario']);assert len(p)==4
            for m in fm:
                ac=p.loc[('adaptive','compound_stress'),m];ab=p.loc[('adaptive','baseline'),m];fc=p.loc[('fixed','compound_stress'),m];fb=p.loc[('fixed','baseline'),m]
                h3.append(dict(window=w,seed=seed,technology=tech,metric=m,adaptive_compound=ac,adaptive_baseline=ab,fixed_compound=fc,fixed_baseline=fb,difference=(ac-ab)-(fc-fb)))
        for (seed,sc),q in tab.groupby(['seed','scenario']):
            p=q.set_index(['governance','technology']);assert len(p)==4
            for m in fm:
                ah=p.loc[('adaptive','high'),m];al=p.loc[('adaptive','low'),m];fh=p.loc[('fixed','high'),m];fl=p.loc[('fixed','low'),m]
                h4.append(dict(window=w,seed=seed,scenario=sc,metric=m,adaptive_high=ah,adaptive_low=al,fixed_high=fh,fixed_low=fl,governance_high=ah-fh,governance_low=al-fl,tech_adaptive=ah-al,tech_fixed=fh-fl,difference=(ah-fh)-(al-fl)))
        simple.append(pairs(tab,['seed','scenario','technology'],'governance','adaptive','fixed',fm,'adaptive-fixed',w))
    h3=pd.DataFrame(h3);h4=pd.DataFrame(h4);simple=pd.concat(simple,ignore_index=True)
    save('05_H3_interactions',h3);save('05_H3_summary',grouped_diffs(h3,['window','technology','metric']));save('05_governance_simple_effects',simple);save('05_governance_simple_summary',grouped_diffs(simple,['window','scenario','technology','metric']))
    save('05_H4_interactions',h4);save('05_H4_summary',stats_long(h4.rename(columns={'metric':'outcome'}),['window','scenario','outcome'],['difference','governance_high','governance_low','tech_adaptive','tech_fixed']).rename(columns={'metric':'effect'}))
    # Step 6 H5
    t['concurrency_band']=pd.cut(t.concurrent_prior_requests,[-1,0,2,5,np.inf],labels=['0','1–2','3–5','6+'])
    t['completion_min']=t.end_min-t.arrival_min
    queue=[]
    for k,q in t.groupby(['scenario','kind','concurrency_band'],observed=True):
        n=len(q); linked=k[1]=='linked'
        row=dict(zip(['scenario','kind','concurrency_band'],k))|dict(n=n,missed=int((~q.linked_timely.astype(bool)).sum()) if linked else np.nan,miss_pp=100*(1-q.linked_timely.astype(float).mean()) if linked else np.nan)
        for m in ['wait_min','completion_min']:
            v=q[m];row|={m+'_'+k2:v2 for k2,v2 in dict(mean=v.mean(),median=v.median(),q25=v.quantile(.25),q75=v.quantile(.75),p90=v.quantile(.9),max=v.max()).items()}
        queue.append(row)
    queue=pd.DataFrame(queue);save('06_H5_ticket_distribution',queue)
    save('06_H5_pool_coverage',t.groupby(['scenario','kind','pool_id','concurrency_band'],observed=True).size().rename('n').reset_index())
    q=cstress[cstress.rollout.eq('direct')];h5=pd.concat([pairs(q,['seed'],'scenario',sc,'baseline',['linked_timely_pp','all_wait_min','support_requests','all_requests'],sc+'-baseline','stress_90_103') for sc in ['support_burst','compound_stress']],ignore_index=True)
    save('06_H5_stress_pairs',h5);save('06_H5_stress_summary',grouped_diffs(h5,['window','contrast','metric']))
    # Step 7 H6
    st['tolerance_group']=np.where(st.executed_wrong,'outside','within')
    st['error_direction']=np.where(st.executed_wrong,np.where(st.order>st.actual_demand,'over','under'),'within')
    def resources(groups):
        rows=[]
        for k,q in st.groupby(groups):
            k=k if isinstance(k,tuple) else (k,)
            sums=q[['actual_demand','served','shortage','delivered','surplus','recovered','discarded','failure_cost']].sum()
            rows.append(dict(zip(groups,k))|dict(n=len(q))|sums.to_dict()|dict(fulfilment_pp=rate(sums.served,sums.actual_demand),discard_per100_served=rate(sums.discarded,sums.served),recovery_pp=rate(sums.recovered,sums.surplus)))
        return pd.DataFrame(rows)
    save('07_H6_tolerance',resources(['scenario','tolerance_group']))
    save('07_H6_error_direction',resources(['scenario','error_direction']))
    st['supply_short']=st.delivered<st.order;st['staff_zero']=st.staff.eq(0)
    save('07_H6_constraint_strata',resources(['scenario','error_direction','supply_short','staff_zero']))
    # Step 8 H7, same seed/condition, cumulative and matched full-adoption periods.
    hm=['failure_cost','total_cost','network_error_pp','active_error_pp','fulfilment_pp','active_store_days','final_active','target_day','incremental_failure_per_ai_day','net_savings_vs_non_ai','cost_per_site_day']
    h7=pd.concat([pairs(core,['scenario','seed'],'rollout',l,rr,hm,l+'-'+rr,'whole') for l,rr in [('adaptive','direct'),('adaptive','fixed'),('fixed','direct'),('adaptive','none'),('fixed','none'),('direct','none')]],ignore_index=True)
    save('08_H7_whole_pairs',h7);save('08_H7_whole_summary',grouped_diffs(h7,['window','scenario','contrast','metric']))
    win=[];winrows=[]; age=[]
    wm=['failure_cost','total_cost','network_error_pp','active_error_pp','fulfilment_pp','active_store_days']
    for (sc,seed),q in cd.groupby(['scenario','seed']):
        for l,rr in [('adaptive','direct'),('adaptive','fixed')]:
            group=q[q.rollout.isin([l,rr])]
            targets=group[group.active.eq(500)].groupby('rollout').day.min()
            if len(targets)!=2:
                winrows.append(dict(scenario=sc,seed=seed,contrast=l+'-'+rr,eligible=False,start=np.nan,open_days=0));continue
            start=int(targets.max());sub=group[group.day>=start];tab=aggregate_days(sub)
            assert tab.open_days.nunique()==1 and len(tab)==2 and sub.active.eq(500).all()
            winrows.append(dict(scenario=sc,seed=seed,contrast=l+'-'+rr,eligible=True,start=start,open_days=int(tab.open_days.iloc[0])))
            win.append(pairs(tab,['scenario','seed'],'rollout',l,rr,wm,l+'-'+rr,'common_full_adoption'))
            parts=[group[(group.rollout==pol)&(group.day>=int(targets[pol]))].sort_values('day').head(28) for pol in [l,rr]]
            if all(len(z)==28 for z in parts):
                age.append(pairs(aggregate_days(pd.concat(parts)),['scenario','seed'],'rollout',l,rr,wm,l+'-'+rr,'first_28_open_days_at_500'))
    save('08_H7_full_adoption_eligibility',pd.DataFrame(winrows));win=pd.concat(win,ignore_index=True);save('08_H7_common_window_pairs',win);save('08_H7_common_window_summary',grouped_diffs(win,['window','scenario','contrast','metric']))
    if age:
        age=pd.concat(age,ignore_index=True);save('08_H7_first28_pairs',age);save('08_H7_first28_summary',grouped_diffs(age,['window','scenario','contrast','metric']))
    # Step 9: pilot MCSE of paired contrasts; targets are expressly illustrative, not accepted thresholds.
    primary=pd.concat([h1.query("window=='stress_90_103' and metric=='local_miss_pp'").assign(hypothesis='H1',context=lambda x:x.contrast),h3.query("window=='stress_90_103' and metric=='local_miss_pp'").assign(hypothesis='H3',context=lambda x:x.technology),h4.query("window=='whole' and metric=='active_error_pp'").assign(hypothesis='H4',context=lambda x:x.scenario),h5.query("metric=='linked_timely_pp'").assign(hypothesis='H5',context=lambda x:x.contrast),h7.query("contrast in ['adaptive-direct','adaptive-fixed'] and metric in ['failure_cost','network_error_pp']").assign(hypothesis='H7',context=lambda x:x.scenario+' / '+x.contrast)],ignore_index=True)
    prec=grouped_diffs(primary,['hypothesis','context','metric'])
    plans=[]
    for row in prec.itertuples():
        targets=[1000,5000,10000] if row.metric=='failure_cost' else [.1,.25,.5]
        for eps in targets:
            sd=row.sd_difference
            plans.append(dict(hypothesis=row.hypothesis,context=row.context,metric=row.metric,n_pilot=row.n,pilot_sd=sd,pilot_mcse=row.mcse_mean_difference,illustrative_target_mcse=eps,plug_in_replicates=max(3,math.ceil((sd/eps)**2)) if np.isfinite(sd) else np.nan,zero_pilot_sd=bool(sd==0)))
    save('09_MCSE_primary',prec);save('09_replication_planning',pd.DataFrame(plans))
    # Step 10 sensitivities paired against exact core scenario/rollout, not generic controls.
    sens=[]
    sm=['active_store_days','final_active','target_day','local_miss_pp','ungoverned_pp','linked_timely_pp','active_error_pp','network_error_pp','fulfilment_pp','discard_per100_served','recovery_pp','failure_cost','total_cost','support_cost','operation_unserved']
    for exp,q in r[r.experiment.str.startswith('sensitivity')].groupby('experiment'):
        combo=q[['scenario','rollout']].drop_duplicates();assert len(combo)==1
        sc,ro=combo.iloc[0];ref=core[(core.scenario==sc)&(core.rollout==ro)]
        x=pd.concat([q,ref],ignore_index=True)
        sens.append(pairs(x,['scenario','rollout','seed'],'experiment',exp,'core',sm,exp+'-core','whole'))
    sens=pd.concat(sens,ignore_index=True);save('10_sensitivity_pairs',sens);save('10_sensitivity_summary',grouped_diffs(sens,['scenario','rollout','contrast','metric']))
    # Step 12 gate decision audit and next-window observed outcomes. Thresholds reconstructed from source.
    gate=g.query("experiment=='core' and rollout=='adaptive'").copy()
    gate['recomputed_pass']=gate.review_rate.ge(.85)&gate.support_rate.ge(.85)&gate.service_rate.ge(.80)&gate.overall.ge(.88)&gate.severe_unresolved_rate.le(.05)
    # Compute missing conditions from same historical window, not assume severe invariant.
    audit=[]
    for row in gate.itertuples():
        hist=cd[(cd.scenario==row.scenario)&(cd.seed==row.seed)&(cd.rollout=='adaptive')&cd.day.ge(row.day-28)&cd.day.lt(row.day)]
        fut=cd[(cd.scenario==row.scenario)&(cd.seed==row.seed)&(cd.rollout=='adaptive')&cd.day.ge(row.day)&cd.day.lt(row.day+28)]
        h=aggregate_days(hist);f=aggregate_days(fut);assert len(h)==1 and len(f)==1
        hz=h.iloc[0];fz=f.iloc[0]
        hist_review=hz.governed/hz.active_store_days
        hist_support=hz.support_timely/hz.support_requests if hz.support_requests else np.nan
        hist_service=hz.active_served/hz.active_demand if hz.active_demand else np.nan
        hist_severe=hz.severe_unresolved/hz.active_store_days
        hist_overall=np.mean([hist_review,hist_support,hist_service])
        recorded=np.array([row.review_rate,row.support_rate,row.service_rate,row.severe_unresolved_rate,row.overall],dtype=float)
        reconstructed=np.array([hist_review,hist_support,hist_service,hist_severe,hist_overall])
        history_matches=bool(np.allclose(recorded,reconstructed,equal_nan=True,atol=1e-10,rtol=1e-10) and row.exposure==hz.active_store_days)
        rep=bool(hz.open_days>=14 and hz.active_store_days>0 and hz.severe_unreviewed_executed==0 and np.isfinite(hist_overall) and hist_review>=.85 and hist_support>=.85 and hist_service>=.80 and hist_overall>=.88 and hist_severe<=.05)
        audit.append(dict(scenario=row.scenario,seed=row.seed,day=row.day,from_stores=row.from_stores,to_stores=row.to_stores,reason=row.reason,recomputed_pass=rep,history_matches=history_matches,consistent=history_matches and rep==(row.reason=='pass'),missing_support=pd.isna(row.support_rate),review_below=bool(row.review_rate<.85),support_below=bool(row.support_rate<.85),service_below=bool(row.service_rate<.80),overall_below=bool(row.overall<.88),severe_above=bool(row.severe_unresolved_rate>.05),next_open_days=fz.open_days,next_active_exposure=fz.active_store_days,next_active_error_pp=fz.active_error_pp,next_fulfilment_pp=fz.fulfilment_pp,next_active_service_pp=rate(fz.active_served,fz.active_demand),next_governed_pp=100-fz.ungoverned_pp,next_linked_timely_pp=fz.linked_timely_pp,next_failure_cost=fz.failure_cost,next_review_below=bool(1-fz.ungoverned_pp/100<.85),next_service_below=bool(fz.active_served/fz.active_demand<.80),next_support_missing=bool(fz.support_requests==0),next_support_below=bool(fz.support_requests>0 and fz.linked_timely_pp<85)))
    gateaud=pd.DataFrame(audit);assert gateaud.consistent.all();save('12_gate_audit_and_next_window',gateaud)
    save('12_gate_descriptive',stats_long(gateaud,['reason'],['next_active_error_pp','next_active_service_pp','next_governed_pp','next_linked_timely_pp','next_failure_cost']).drop(columns='mcse'))
    # Objective diagnostics: raw daily trajectories and baseline/stress charts.
    plt.rcParams.update({'font.size':10,'axes.spines.top':False,'axes.spines.right':False,'figure.dpi':150,'axes.titleweight':'bold'})
    def figsave(fig,name):fig.tight_layout();fig.savefig(figs/(name+'.png'),dpi=180,bbox_inches='tight');plt.close(fig)
    fig,axs=plt.subplots(1,2,figsize=(11,4.3),sharey=True)
    for ax,sc in zip(axs,['baseline','compound_stress']):
        for pol in POL:
            p=cd[(cd.scenario==sc)&(cd.rollout==pol)].pivot(index='day',columns='seed',values='active')
            ax.step(p.index,p.mean(axis=1),where='post',color=COL[pol],label=pol);ax.fill_between(p.index,p.min(axis=1),p.max(axis=1),step='post',color=COL[pol],alpha=.12)
        ax.axvspan(90,103,color='grey',alpha=.12);ax.set(title=sc.replace('_',' ').title(),xlabel='Calendar day',ylim=(-10,520))
    axs[0].set_ylabel('Active AI stores');axs[1].legend(frameon=False,loc='lower right');fig.suptitle('Rollout trajectories: mean and observed seed range');figsave(fig,'01_rollout_trajectories')
    pp=pressure_table(['scenario','pressure_band']);fig,ax=plt.subplots(figsize=(8,4))
    order=['<=0.8','0.8–1','1–1.25','>1.25','zero_staff'];p=pp.pivot(index='pressure_band',columns='scenario',values='local_miss_pp').reindex(order)
    p.plot.bar(ax=ax,color=['#2563eb','#b45309']);ax.set(title='H1 | Pressure bands and missed local reviews',ylabel='Missed local reviews (%)',xlabel='Expected work pressure (first seed)');ax.tick_params(axis='x',rotation=0);figsave(fig,'02_pressure')
    fig,axs=plt.subplots(1,2,figsize=(10,4))
    for ax,sc in zip(axs,['baseline','compound_stress']):
        q=fac[fac.scenario==sc]
        for gov,c in [('fixed','#64748b'),('adaptive','#047857')]:
            qq=q[q.governance==gov].groupby('technology').active_error_pp.mean().reindex(['low','high'])
            ax.plot(['Low','High'],qq,marker='o',color=c,label=gov)
        ax.set(title=sc.replace('_',' ').title(),xlabel='Assumed technology',ylabel='Active executed error (%)')
    axs[1].legend(frameon=False);fig.suptitle('H4 | Technology × governance cell means (three seeds)');figsave(fig,'03_factorial')
    fig,ax=plt.subplots(figsize=(8,4));qq=queue[queue.kind=='linked'].pivot(index='concurrency_band',columns='scenario',values='miss_pp').reindex(['0','1–2','3–5','6+'])
    qq.plot.bar(ax=ax,color=['#2563eb','#b45309']);ax.set(title='H5 | Linked deadline misses by prior outstanding tickets',ylabel='Missed deadline (%)',xlabel='Other outstanding requests (first seed)');ax.tick_params(axis='x',rotation=0);figsave(fig,'04_queue')
    fig,ax=plt.subplots(figsize=(9,4.5));p=core.groupby(['scenario','rollout']).net_savings_vs_non_ai.mean().unstack().reindex(index=SCENS,columns=POL[1:])/1000
    p.plot.bar(ax=ax,color=[COL[x] for x in POL[1:]]);ax.axhline(0,color='black',lw=.8);ax.set(title='H7 | Net total savings against no-AI comparator',ylabel='Thousand synthetic cost units',xlabel='');ax.set_xticklabels([x.replace('_',' ') for x in SCENS],rotation=25,ha='right');figsave(fig,'05_non_ai_comparison')
    fig,ax=plt.subplots(figsize=(8,4));p=core.query("rollout!='none'")
    for pol in POL[1:]:
        q=p[p.rollout==pol];ax.scatter(q.active_store_days,q.failure_cost_change_vs_non_ai/1000,color=COL[pol],label=pol,alpha=.8)
    ax.axhline(0,color='black',lw=.8);ax.set(title='H7 | Exposure versus additional failure cost',xlabel='AI site-open-days',ylabel='Incremental failure cost (thousands)');ax.legend(frameon=False);figsave(fig,'06_exposure_tradeoff')
    manifest={'archive_sha256':hashlib.sha256(Path(a.archive).read_bytes()).hexdigest(),'python':platform.python_version(),'pandas':pd.__version__,'numpy':np.__version__,'matplotlib':matplotlib.__version__,'runs':len(r),'core_runs':len(core),'factorial_runs':len(fac),'daily_rows':len(d),'active_detail_rows':len(st),'tickets':len(t),'gate_records_core_adaptive':len(gateaud),'gate_reconstruction_pass':int(gateaud.consistent.sum()),'note':'Synthetic exploratory analysis, three seeds and fixed inputs. No p-values, inferential intervals, or empirical validation.'}
    (root/'analysis_manifest.json').write_text(json.dumps(manifest,indent=2))
    print(json.dumps(manifest,indent=2))
if __name__=='__main__':main()
