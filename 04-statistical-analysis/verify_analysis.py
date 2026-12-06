"""Independent checks of key analytical outputs against original archive, not field validation."""
import argparse, json, zipfile
from pathlib import Path,PurePosixPath
import pandas as pd
import numpy as np
p=argparse.ArgumentParser();p.add_argument('archive');p.add_argument('result_dir');a=p.parse_args()
root=Path(a.result_dir);out=root/'outputs'
def read(n):return pd.read_csv(out/(n+'.csv'))
with zipfile.ZipFile(a.archive) as z:
 def raw(n):return pd.read_csv(z.open(next(x for x in z.namelist() if not x.startswith('__MACOSX/') and PurePosixPath(x).name==n)))
 r=raw('run_summary.csv');d=raw('daily_network.csv')
core=r.query("experiment=='core'");fac=r.query("experiment=='factorial'")
checks={}
def ck(n,b):checks[n]=bool(b)
ck('all_outputs_present',len(list(out.glob('*.csv')))==40)
ck('six_figures',len(list((root/'figures').glob('*.png')))==6)
ck('core_72',len(core)==72)
ck('factorial_24',len(fac)==24)
h7=read('08_H7_whole_pairs'); q=h7.query("contrast=='adaptive-direct' and metric=='failure_cost'").sort_values(['scenario','seed'])
piv=core.pivot(index=['scenario','seed'],columns='rollout',values='failure_cost').sort_index()
ck('H7_paired_failure',len(q)==18 and np.allclose(q.difference,piv.adaptive-piv.direct))
ck('H7_none_comparator_all',int((core.query("rollout!='none'").net_savings_vs_non_ai<0).sum())==54)
f=read('05_H4_interactions').query("window=='whole' and metric=='active_error_pp'").sort_values(['scenario','seed'])
w=fac.pivot(index=['scenario','seed'],columns=['governance','technology'],values='active_decision_error_rate').sort_index()*100
ck('H4_interaction',np.allclose(f.difference,(w[('adaptive','high')]-w[('fixed','high')])-(w[('adaptive','low')]-w[('fixed','low')])))
h3=read('05_H3_interactions').query("window=='stress_90_103' and metric=='local_miss_pp'").sort_values(['seed','technology'])
s=d.query("experiment=='factorial' and 90<=day<=103").groupby(['seed','technology','scenario','governance'])[['missed_local','active']].sum()
w=(100*s.missed_local/s.active).unstack(['scenario','governance']).sort_index()
ck('H3_stress_interaction',np.allclose(h3.difference,(w[('compound_stress','adaptive')]-w[('baseline','adaptive')])-(w[('compound_stress','fixed')]-w[('baseline','fixed')])))
w=read('08_H7_common_window_pairs'); u=read('08_H7_full_adoption_eligibility')
ck('H7_common_windows_36',len(u)==36 and u.eligible.all() and u.open_days.between(61,121).all())
ck('H7_common_failure_error_zero',len(w[w.metric.isin(['failure_cost','network_error_pp','active_error_pp','fulfilment_pp'])])==144 and w[w.metric.isin(['failure_cost','network_error_pp','active_error_pp','fulfilment_pp'])].difference.eq(0).all())
ck('H7_setup_cost_included',w.query("contrast=='adaptive-direct' and metric=='total_cost'").difference.eq(30000).all())
s=read('10_sensitivity_pairs');ck('sensitivity_matched',s.groupby(['contrast','metric']).size().eq(3).all())
g=read('12_gate_audit_and_next_window');ck('gates_reconstructed',len(g)==156 and g.consistent.all() and g.history_matches.all() and g.reason.value_counts().to_dict()=={'pass':126,'hold':30})
mc=read('09_MCSE_primary');ck('MCSE_n_three',mc.n.eq(3).all() and np.allclose(mc.mcse_mean_difference,mc.sd_difference/np.sqrt(3)))
h2=read('04_H2_run_decomposition');ck('H2_residual_retained',h2.blocked_residual.ne(0).sum()==16)
ck('no_missing_active_detail_groups',read('04_H2_detail').query("governance_status=='all'").active.sum()==241200)
res={'passed':sum(checks.values()),'failed':sum(not v for v in checks.values()),'checks':checks}
(root/'verification.json').write_text(json.dumps(res,indent=2));print(json.dumps(res,indent=2));raise SystemExit(bool(res['failed']))
