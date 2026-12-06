"""Beyond Pilots research showcase: hybrid daily agent / discrete-event model.
All results are conditional on synthetic inputs and assumed behavioral rules.
"""
from dataclasses import dataclass, asdict
from pathlib import Path
import heapq
import math
import numpy as np
import pandas as pd

STAGES = (5, 10, 20, 30, 60, 100, 200, 500)

@dataclass(frozen=True)
class Parameters:
    # Illustrative, not calibrated; see MODEL_GUIDE.md.
    normal_operation_minutes: float = 30
    zero_frontline_work: float = 60
    review_effort: int = 10
    review_deadline: int = 60
    support_effort: int = 20
    external_probability: float = .03
    supplier_probability: float = .01
    supplier_fill: float = .70
    model_noise_low: float = .05
    model_noise_high: float = .20
    disagreement_threshold: float = .15
    severe_threshold: float = .45
    error_tolerance: float = .20
    adaptive_pressure: float = 1.0
    central_skill: float = .85
    frontline_meals_per_worker: float = 60
    recovery_fraction: float = .25
    recovery_meals_per_worker: float = 5
    meal_cost: float = 2
    shortage_cost: float = 4
    disposal_cost: float = .5
    recovery_cost: float = .25
    manager_minute_cost: float = .5
    frontal_minute_cost: float = .25
    support_minute_cost: float = .7
    ai_day_cost: float = 2
    ai_setup_cost: float = 100
    stage_interval: int = 28
    gate_min_open_days: int = 14
    gate_review_min: float = .85
    gate_support_min: float = .85
    gate_service_min: float = .80
    gate_overall_min: float = .88
    gate_severe_unresolved_max: float = .05

@dataclass(frozen=True)
class Arm:
    rollout: str
    scenario: str
    governance: str = "adaptive"
    technology: str = "high"
    experiment: str = "core"
    support_multiplier: float = 1
    recovery_multiplier: float = 1

class InputData:
    def __init__(self, root):
        root = Path(root)
        s = pd.read_csv(root/"stores.csv").sort_values("rollout_rank").reset_index(drop=True)
        c = pd.read_csv(root/"calendar.csv").sort_values("day_index").reset_index(drop=True)
        d = pd.read_csv(root/"store_days.csv")
        assert len(s)==500 and s.rollout_rank.tolist()==list(range(1,501))
        assert not d.duplicated(["store_id","date"]).any()
        assert len(d)==len(s)*len(c) and c.date.is_unique and s.store_id.is_unique
        assert c.day_index.tolist()==list(range(-56,365))
        d = d.set_index(["date","store_id"]).reindex(pd.MultiIndex.from_product([c.date,s.store_id],names=["date","store_id"]))
        assert not d.isna().any().any()
        self.s,self.c=s,c
        self.n=len(s)
        self.arr={name:d[name].to_numpy().reshape(len(c), self.n) for name in d}
        self.scenarios=pd.read_csv(root/"stress_scenarios.csv").set_index("scenario")
        self.pools=pd.read_csv(root/"support_pools.csv").sort_values("pool_id")
        self.pool_idx=s.pool_id.map({p:i for i,p in enumerate(self.pools.pool_id)}).to_numpy()
        assert not pd.isna(self.pool_idx).any()
        self.hours=pd.read_csv(root/"incident_hour_proxy.csv")
        self.priority=pd.read_csv(root/"incident_priority_proxy.csv")
        self.hour_cdf=np.cumsum(self.hours.probability.to_numpy()); self.hour_cdf[-1]=1
        self.priority_cdf=np.cumsum(self.priority.probability.to_numpy()); self.priority_cdf[-1]=1
        a=pd.read_csv(root/"assumptions.csv").set_index("parameter").baseline
        self.params=Parameters(review_effort=int(a.review_effort_minutes), review_deadline=int(a.review_deadline_minutes),
            support_effort=int(a.central_service_effort_minutes), external_probability=float(a.external_incident_probability_per_open_store_day),
            supplier_probability=float(a.supplier_disruption_probability_per_open_store_day), stage_interval=int(a.rollout_fixed_stage_interval_days),
            frontal_minute_cost=.25)
        self.shift_minutes=int(a.frontline_shift_minutes)
        self.manager_shift_minutes=int(a.manager_shift_minutes)
        self.base=s.baseline_meals.to_numpy()
        self.scheduled=s.scheduled_operational_staff.to_numpy()
        self.manager_allowance=s.review_minutes_per_manager_nominal.to_numpy()
        self.skill=s.manager_skill_assumption.to_numpy()
        self.open_indices=np.flatnonzero((c.open_day==1)&(c.phase=="experiment"))
        self.open_days=c.day_index.to_numpy()[self.open_indices]
        self.open_set=set(self.open_days)

class ForecastAgents:
    """One rolling history per store & weekday, vectorized for efficiency."""
    def __init__(self,data):
        self.history=np.zeros((5,4,data.n))
        self.count=np.zeros(5,dtype=int)
        for i in np.flatnonzero((data.c.phase=="warmup")&(data.c.open_day==1)):
            self.observe(int(data.c.day_of_week.iloc[i]), data.arr["potential_meal_demand"][i])
        assert (self.count>=4).all()
    def predict(self,w):
        h=self.history[w]
        # Fallback: same weekday last 4 mean (Step 1); candidate: recent weighted average.
        return h.mean(axis=0), np.average(h,axis=0,weights=[1,2,3,4])
    def observe(self,w,y):
        self.history[w,:-1]=self.history[w,1:]
        self.history[w,-1]=y
        self.count[w]+=1

class SupportPool:
    """FCFS discrete-event queue, finite specialist rosters, carryover across open days.
    Time is calendar minutes from experiment start; productive shift begins at 08:00.
    """
    def __init__(self,specialists,minutes,open_days):
        if specialists<1 or not 1<=minutes<=480:
            raise ValueError("Invalid support roster")
        self.free=[0]*specialists
        self.minutes=minutes
        self.open_days=set(open_days)
        self.last_arrival=-1
        self.pending=[]
        # Extend calendar beyond the horizon only to measure completion of end-horizon backlog.
        self.final_day=max(open_days)
    def is_open(self,day):
        return day in self.open_days or (day>self.final_day and (day+4)%7<5)
    def next_work(self,t):
        while True:
            day,minute=divmod(t,1440)
            if self.is_open(day) and minute<self.minutes:
                return t
            t=(day+1)*1440
    def advance(self,start,effort):
        t=start
        while effort:
            t=self.next_work(t)
            remain=self.minutes-t%1440
            use=min(remain,effort)
            t+=use; effort-=use
        return t
    def assign(self,arrival,effort):
        assert arrival>=self.last_arrival and effort>0
        self.last_arrival=arrival
        while self.pending and self.pending[0]<=arrival: heapq.heappop(self.pending)
        self.concurrent_at_arrival=len(self.pending)
        free=heapq.heappop(self.free)
        start=self.next_work(max(free,arrival))
        end=self.advance(start,effort)
        heapq.heappush(self.free,end)
        heapq.heappush(self.pending,end)
        return start,end

def manager_schedule(managers,allowance,operations,effort,deadline,review_first,active):
    """Local work within review deadline. One review cannot be split across people."""
    budget_each=np.minimum(allowance,deadline).astype(int)
    slots=np.arange(max(1,int(managers.max())))
    budgets=np.where(slots[None,:]<managers[:,None],budget_each[:,None],0)
    available=budgets.copy()
    n=len(managers); ii=np.arange(n)
    reviewed=np.zeros(n,dtype=bool)
    # Reserved review priority is not extra capacity.
    first=active & review_first & (available.max(axis=1)>=effort)
    j=available.argmax(axis=1); available[ii[first],j[first]]-=effort
    reviewed|=first
    todo=operations.astype(int).copy()
    for j in range(available.shape[1]):
        done=np.minimum(todo,available[:,j]); available[:,j]-=done; todo-=done
    later=active & ~reviewed & (available.max(axis=1)>=effort)
    j=available.argmax(axis=1); available[ii[later],j[later]]-=effort
    reviewed|=later
    completed=operations-todo
    assert np.all(completed+reviewed*effort+available.sum(axis=1)==budgets.sum(axis=1))
    return reviewed,completed,todo,budgets.sum(axis=1)

def readiness(window,p):
    if not window: return False,dict(reason="no_history")
    w=pd.DataFrame(window)
    exposure=w.active.sum()
    if len(w)<p.gate_min_open_days or exposure==0:
        return False,dict(reason="insufficient_history")
    review=w.governed.sum()/exposure
    # No linked tickets means support is not observed; readiness cannot be certified.
    support=w.support_timely.sum()/w.support_requests.sum() if w.support_requests.sum() else np.nan
    service=w.active_served.sum()/w.active_demand.sum() if w.active_demand.sum() else np.nan
    severe=w.severe_unresolved.sum()/exposure
    overall=np.mean([review,support,service])
    ok=bool(np.isfinite(overall) and review>=p.gate_review_min and support>=p.gate_support_min
        and service>=p.gate_service_min and overall>=p.gate_overall_min
        and severe<=p.gate_severe_unresolved_max and w.severe_unreviewed_executed.sum()==0)
    return ok,dict(reason="pass" if ok else "hold",review_rate=review,support_rate=support,
        service_rate=service,severe_unresolved_rate=severe,overall=overall,exposure=int(exposure))

def rng_arrays(seed, days, n):
    """Fixed arrays indexed by day/store; common draws across all treatment arms."""
    g=np.random.default_rng(seed)
    shape=(days,n)
    return dict(noise=g.standard_normal(shape),local=g.random(shape),central=g.random(shape),tie=g.random(shape),
        staff=g.random((days,n,30)),manager=g.random((days,n,10)))

def simulate(data,arm,seed,p=None,detail=False):
    p=p or data.params
    if arm.rollout not in ("none","direct","fixed","adaptive"): raise ValueError(arm.rollout)
    assert arm.governance in ("fixed","adaptive") and arm.technology in ("low","high")
    scenario=data.scenarios.loc[arm.scenario]
    r=rng_arrays(seed,len(data.c),data.n)
    agents=ForecastAgents(data)
    pools=[SupportPool(max(1,int(round(x.nominal_specialists*arm.support_multiplier))),
        int(x.productive_minutes_per_specialist),data.open_days) for x in data.pools.itertuples()]
    stage=0; n_active=0 if arm.rollout=="none" else STAGES[0]
    prev_active=0; next_check=p.stage_interval; window=[]; daily=[]; gates=[]; detail_rows=[]; ticket_rows=[]
    for ix in data.open_indices:
        day=int(data.c.day_index.iloc[ix]); date=data.c.date.iloc[ix]; w=int(data.c.day_of_week.iloc[ix])
        if arm.rollout!="none" and day>=next_check and n_active<STAGES[-1]:
            before=n_active
            if arm.rollout=="direct": n_active=STAGES[-1]; decision={"reason":"direct"}
            elif arm.rollout=="fixed": stage=min(stage+1,len(STAGES)-1); n_active=STAGES[stage]; decision={"reason":"fixed_interval"}
            else:
                eligible,decision=readiness([x for x in window if x["day"]>=day-p.stage_interval],p)
                if eligible: stage=min(stage+1,len(STAGES)-1); n_active=STAGES[stage]
            gates.append(dict(day=day,date=date,from_stores=before,to_stores=n_active,**decision))
            next_check+=p.stage_interval
        active=np.arange(data.n)<n_active
        new=np.arange(data.n)<n_active
        new &= np.arange(data.n)>=prev_active
        prev_active=n_active
        base, weighted=agents.predict(w)
        forecast=np.maximum(0,np.rint(weighted*(1+(p.model_noise_low if arm.technology=="high" else p.model_noise_high)*r["noise"][ix]))).astype(int)
        fallback=np.maximum(0,np.rint(base)).astype(int)
        # Day's staffing is observable before decisions; current demand is not.
        stressed=int(scenario.start_day_inclusive)<=day<=int(scenario.end_day_inclusive)
        mult=float(scenario.staff_availability_multiplier) if stressed else 1
        workers=data.arr["frontline_staff_present"][ix].astype(int)
        managers=data.arr["managers_present"][ix].astype(int)
        assert workers.max()<=r["staff"].shape[2] and managers.max()<=r["manager"].shape[2]
        workers=((np.arange(r["staff"].shape[2])[None,:]<workers[:,None])&(r["staff"][ix]<mult)).sum(axis=1)
        managers=((np.arange(r["manager"].shape[2])[None,:]<managers[:,None])&(r["manager"][ix]<mult)).sum(axis=1)
        normal=data.base/data.scheduled
        pressure=np.divide(fallback,workers*normal,out=np.full(data.n,np.nan),where=workers>0)
        operations=np.where(workers>0,np.ceil(p.normal_operation_minutes*np.nan_to_num(pressure)),p.zero_frontline_work).astype(int)
        disagreement=np.abs(forecast-fallback)/np.maximum(fallback,1)
        flagged=active&(disagreement>=p.disagreement_threshold)
        severe=active&(disagreement>=p.severe_threshold)
        prioritize=(arm.governance=="adaptive")&(flagged|(np.nan_to_num(pressure,nan=np.inf)>=p.adaptive_pressure))
        reviewed,op_done,op_unserved,budget=manager_schedule(managers,data.manager_allowance,operations,p.review_effort,p.review_deadline,prioritize,active)
        # At opening, risk flags and predicted local capacity trigger linked support requests.
        linked=active&flagged&(~reviewed|severe)
        extmult=float(scenario.external_incident_probability_multiplier) if stressed else 1
        external=data.arr["u_external_incident"][ix]<min(1,p.external_probability*extmult)
        hours=data.hours.hour_local.to_numpy()[np.searchsorted(data.hour_cdf,data.arr["u_incident_hour"][ix],side="right").clip(0,len(data.hour_cdf)-1)]
        priorities=data.priority.priority.to_numpy()[np.searchsorted(data.priority_cdf,data.arr["u_incident_priority"][ix],side="right").clip(0,len(data.priority_cdf)-1)]
        tickets=[(0,int(j),"linked") for j in np.flatnonzero(linked)]
        tickets += [((int(hours[j])-8)*60,int(j),"external") for j in np.flatnonzero(external)]
        tickets.sort(key=lambda x:(x[0],r["tie"][ix,x[1]],x[2]))
        timely=np.zeros(data.n,dtype=bool); waits=np.full(data.n,np.nan)
        all_wait=[]; pool_ticket_count=np.bincount([data.pool_idx[j] for _,j,_ in tickets],minlength=len(pools))
        for minute,j,kind in tickets:
            pool=int(data.pool_idx[j]); arrival=day*1440+minute
            start,end=pools[pool].assign(arrival,p.support_effort)
            wait=start-arrival; all_wait.append(wait)
            hit=end<=day*1440+p.review_deadline if kind=="linked" else None
            if kind=="linked": timely[j]=hit; waits[j]=wait
            if detail: ticket_rows.append(dict(date=date,day=day,store_id=data.s.store_id.iloc[j],pool_id=data.pools.pool_id.iloc[pool],kind=kind,
                proxy_priority=priorities[j] if kind=="external" else "",arrival_min=arrival,start_min=start,end_min=end,
                wait_min=wait,concurrent_prior_requests=pools[pool].concurrent_at_arrival,linked_timely=hit,pool_daily_requests=int(pool_ticket_count[pool])))
        # Observable disagreement is not ground truth. Reviewers may adopt the independent fallback.
        governed=active&(reviewed|timely)
        local_action=reviewed&flagged&(r["local"][ix]<data.skill)
        central_action=timely&flagged&(r["central"][ix]<p.central_skill)
        changed=active&(local_action|central_action)
        # Mandatory high-disagreement fail-safe: no unreviewed severe candidate executed.
        blocked=severe&~governed
        use_candidate=active&~changed&~blocked
        order=np.where(use_candidate,forecast,fallback)
        assert not np.any(severe&~governed&use_candidate)
        # Reveal actual demand only after order is chosen.
        demand=data.arr["potential_meal_demand"][ix].astype(int)
        if stressed: demand=np.rint(demand*float(scenario.demand_multiplier)).astype(int)
        disrupted=data.arr["u_supplier_disruption"][ix]<min(1,p.supplier_probability*(float(scenario.supplier_disruption_probability_multiplier) if stressed else 1))
        delivered=np.where(disrupted,np.floor(order*p.supplier_fill),order).astype(int)
        produced=np.minimum(delivered,np.floor(workers*p.frontline_meals_per_worker)).astype(int)
        served=np.minimum(produced,demand)
        shortage=demand-served; surplus=delivered-served
        # Conditional hypothetical recovery: only staffed, capped, eligible surplus.
        recovered=np.minimum(np.floor(surplus*min(1,p.recovery_fraction*arm.recovery_multiplier)),np.floor(workers*p.recovery_meals_per_worker)).astype(int)
        discarded=surplus-recovered
        assert np.all(delivered==served+recovered+discarded) and np.all(demand==served+shortage)
        wrong=active&(np.abs(forecast-demand)>p.error_tolerance*np.maximum(demand,1))
        executed_wrong=np.abs(order-demand)>p.error_tolerance*np.maximum(demand,1)
        unresolved=wrong&~governed  # unreviewed incorrect candidate, not a detection claim
        unflagged_wrong=wrong&~flagged
        corrected=wrong&~executed_wrong&changed
        harmful_change=active&~wrong&executed_wrong&changed
        failure=shortage*p.shortage_cost+discarded*p.disposal_cost
        support_cost=sum(len(pool.free)*pool.minutes*p.support_minute_cost for pool in pools)
        site_cost=delivered*p.meal_cost+failure+recovered*p.recovery_cost+workers*data.shift_minutes*p.frontal_minute_cost+managers*data.manager_shift_minutes*p.manager_minute_cost+active*p.ai_day_cost+new*p.ai_setup_cost
        total=float(site_cost.sum()+support_cost)
        rec=dict(day=day,date=date,active=int(active.sum()),new_ai=int(new.sum()),governed=int(governed.sum()),local_reviewed=int(reviewed.sum()),
            missed_local=int((active&~reviewed).sum()),support_requests=int(linked.sum()),support_timely=int(timely.sum()),
            external_requests=int(external.sum()),all_requests=len(tickets),wait_sum=float(sum(all_wait)),wait_max=float(max(all_wait,default=0)),
            severe_unresolved=int(blocked.sum()),severe_unreviewed_executed=int((severe&~governed&use_candidate).sum()),
            active_demand=int(demand[active].sum()),active_served=int(served[active].sum()),demand=int(demand.sum()),served=int(served.sum()),
            wrong_candidate=int(wrong.sum()),unreviewed_wrong=int(unresolved.sum()),unflagged_wrong=int(unflagged_wrong.sum()),
            corrected=int(corrected.sum()),harmful_change=int(harmful_change.sum()),active_executed_wrong=int((active&executed_wrong).sum()),
            executed_wrong=int(executed_wrong.sum()),shortage=int(shortage.sum()),surplus=int(surplus.sum()),recovered=int(recovered.sum()),
            discarded=int(discarded.sum()),delivered=int(delivered.sum()),operation_unserved=int(op_unserved.sum()),
            zero_workers=int((workers==0).sum()),zero_managers=int((managers==0).sum()),review_budget=int(budget.sum()),
            total_cost=total,failure_cost=float(failure.sum()),support_cost=support_cost)
        daily.append(rec); window.append(rec)
        if detail:
            detail_rows.append(pd.DataFrame(dict(date=date,day=day,store_id=data.s.store_id,pool_id=data.s.pool_id,active=active,
                forecast=forecast,fallback=fallback,actual_demand=demand,staff=workers,managers=managers,expected_pressure=pressure,
                realised_meals_per_staff_hour=np.divide(demand,workers*data.shift_minutes/60,out=np.full(data.n,np.nan),where=workers>0),
                review_budget=budget,operation_requested=operations,operation_unserved=op_unserved,local_review=reviewed,governed=governed,
                flagged=flagged,severe=severe,linked=linked,support_timely=timely,support_wait_min=waits,
                wrong_candidate=wrong,unreviewed_wrong=unresolved,unflagged_wrong=unflagged_wrong,changed=changed,blocked=blocked,corrected=corrected,harmful_change=harmful_change,
                candidate_executed=use_candidate,order=order,executed_wrong=executed_wrong,delivered=delivered,served=served,
                shortage=shortage,surplus=surplus,recovered=recovered,discarded=discarded,site_cost=site_cost,failure_cost=failure)))
        # Assume prior potential demand is observable after closing (explicit simplifying assumption).
        agents.observe(w,demand)
    d=pd.DataFrame(daily)
    info=asdict(arm)|{"seed":seed}
    for frame in [d]: 
        for k,v in info.items(): frame[k]=v
    g=pd.DataFrame(gates)
    if not g.empty:
        for k,v in info.items(): g[k]=v
    detail_frame=pd.concat(detail_rows,ignore_index=True) if detail_rows else pd.DataFrame()
    tickets_frame=pd.DataFrame(ticket_rows)
    for frame in (detail_frame,tickets_frame):
        if not frame.empty:
            for k,v in info.items(): frame[k]=v
    return d,g,detail_frame,tickets_frame
