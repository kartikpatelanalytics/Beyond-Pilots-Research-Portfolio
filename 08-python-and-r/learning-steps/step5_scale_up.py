"""Beyond Pilots | Stage 5: scale-dependent governance capacity.

Compare nested rollout sizes over the SAME 365-day horizon, not a sequence
of actual rollout dates. Fixed manager/central resources, same forecasting
and review algorithms as stages 1–4. Escalations occur after original local
deadline. Pilot-only assumptions expanded to active stores; no background
jobs, no carryover, no safety certification, no empirical hypothesis test.
"""
from argparse import ArgumentParser
from math import ceil
from pathlib import Path

import pandas as pd

from step1_store_agents import HISTORY_WEEKS, StoreAgent
from step2_manager_agents import (schedule, NORMAL_OPERATION_MINUTES,
                                  ZERO_FRONTLINE_OPERATION_MINUTES)
from step3_support_agents import queue
from step4_governance import choose

SIZES = (5, 10, 20, 30, 60, 100, 200, 500)


def prepare(data_dir):
    stores = pd.read_csv(data_dir / "stores.csv")
    calendar = pd.read_csv(data_dir / "calendar.csv")
    days = pd.read_csv(data_dir / "store_days.csv")
    if sorted(stores.rollout_rank.tolist()) != list(range(1, 501)):
        raise ValueError("Expected unique rollout ranks 1–500")
    rows = days.merge(calendar[["date", "day_of_week", "phase", "open_day"]],
                      on="date", validate="many_to_one")
    rows = rows.loc[rows.open_day.eq(1)].sort_values(["store_id", "date"]).copy()
    if rows.duplicated(["store_id", "date"]).any():
        raise ValueError("Duplicate store-days")
    # Every prediction uses only four previous matching weekday observations.
    rows["forecast_meals"] = rows.groupby(["store_id", "day_of_week"],
        sort=False).potential_meal_demand.transform(
        lambda s: s.shift(1).rolling(HISTORY_WEEKS, min_periods=HISTORY_WEEKS).mean())
    warmup = rows.loc[rows.phase.eq("warmup")]
    fallback = warmup.groupby(["store_id", "day_of_week"]).potential_meal_demand.mean().round()
    fallback = fallback.rename("fallback_meals").reset_index()
    rows = rows.loc[rows.phase.eq("experiment")].merge(
        fallback, on=["store_id", "day_of_week"], validate="many_to_one").merge(
        stores[["store_id", "pool_id", "rollout_rank", "baseline_meals",
                "scheduled_operational_staff", "review_minutes_per_manager_nominal"]],
        on="store_id", validate="many_to_one")
    if rows[["forecast_meals", "fallback_meals"]].isna().any().any():
        raise ValueError("Missing historical inputs")
    rows["forecast_meals"] = rows.forecast_meals.round().astype(int)
    rows["fallback_meals"] = rows.fallback_meals.astype(int)
    return rows


def run(data_dir):
    rows = prepare(data_dir)
    out = data_dir / "results"
    previous = pd.read_csv(out / "step1_pilot_forecasts.csv")
    pilot = rows.loc[rows.rollout_rank.le(5)].merge(
        previous[["store_id", "date", "forecast_meals"]],
        on=["store_id", "date"], validate="one_to_one", suffixes=("", "_previous"))
    if len(pilot) != len(previous) or not pilot.forecast_meals.eq(pilot.forecast_meals_previous).all():
        raise ValueError("Pilot forecasts do not reproduce stage 1")

    assumptions = pd.read_csv(data_dir / "assumptions.csv").set_index("parameter")
    effort = int(assumptions.loc["review_effort_minutes", "baseline"])
    deadline = int(assumptions.loc["review_deadline_minutes", "baseline"])
    service_effort = int(assumptions.loc["central_service_effort_minutes", "baseline"])
    pools = pd.read_csv(data_dir / "support_pools.csv").set_index("pool_id")
    prior = pd.read_csv(out / "step2_manager_summary.csv").set_index("policy")
    prior_support = pd.read_csv(out / "step3_support_summary.csv")
    prior_support = prior_support.loc[prior_support.scenario.eq("nominal")].set_index("policy")
    prior_gov = pd.read_csv(out / "step4_governance_summary.csv")
    prior_gov = prior_gov.loc[prior_gov.governance.eq("review_gated")].set_index("manager_policy")
    records = []
    daily_records = []
    for policy in ("operations_first", "review_first"):
        local = []
        for r in rows.itertuples(index=False):
            workers = int(r.frontline_staff_present)
            if workers:
                pressure = (r.forecast_meals / workers) / (r.baseline_meals / r.scheduled_operational_staff)
                operations = ceil(NORMAL_OPERATION_MINUTES * pressure)
            else:
                operations = ZERO_FRONTLINE_OPERATION_MINUTES
            result = schedule(int(r.managers_present),
                min(int(r.review_minutes_per_manager_nominal), deadline), operations,
                effort, policy)
            reviewed = not result["review_missed"]
            quantity, source = choose(r.forecast_meals, r.fallback_meals, reviewed, "review_gated")
            local.append((r.date, r.store_id, r.pool_id, r.rollout_rank,
                          int(not reviewed), result["operation_minutes_unserved"],
                          abs(quantity-r.potential_meal_demand)))
        local = pd.DataFrame(local, columns=["date", "store_id", "pool_id", "rollout_rank",
                                            "missed", "unserved_work_minutes", "planning_error"])
        for size in SIZES:
            active = local.loc[local.rollout_rank.le(size)]
            missed = active.loc[active.missed.eq(1)]
            events_by_day = {}
            for (day, pool), batch in missed.groupby(["date", "pool_id"], sort=False):
                roster = pools.loc[pool]
                arrivals = [(deadline, sid) for sid in batch.store_id]
                for event in queue(arrivals, int(roster.nominal_specialists),
                                   int(roster.productive_minutes_per_specialist), service_effort):
                    events_by_day.setdefault(day, []).append(event)
            total_requests, total_timely, total_served, waits = 0, 0, 0, []
            for day, group in active.groupby("date", sort=True):
                tickets = events_by_day.get(day, [])
                timely = sum(e[-1] for e in tickets)
                served = sum(e[4] is not None for e in tickets)
                assert len(tickets) == group.missed.sum()
                total_requests += len(tickets)
                total_served += served
                total_timely += timely
                waits.extend(e[5] for e in tickets if e[5] is not None)
                daily_records.append(dict(active_stores=size, manager_policy=policy, date=day,
                    review_requests=len(group), local_reviews_missed=int(group.missed.sum()),
                    support_escalations=len(tickets), support_timely=timely,
                    support_served_late=served-timely, support_unserved=len(tickets)-served))
            if size == 5:
                assert total_requests == int(prior.loc[policy, "reviews_missed"])
                assert total_timely == int(prior_support.loc[policy, "support_timely"])
                assert abs(active.planning_error.mean() -
                    prior_gov.loc[policy, "mean_absolute_planning_error"]) < 1e-8
            records.append(dict(active_stores=size, manager_policy=policy,
                review_requests=len(active), local_reviews_missed=total_requests,
                local_miss_pct=100*total_requests/len(active),
                support_escalations=total_requests, support_timely=total_timely,
                support_served_late=total_served-total_timely,
                support_unserved=total_requests-total_served,
                support_miss_pct=(100*(total_requests-total_timely)/total_requests
                                  if total_requests else None),
                mean_served_wait_minutes=sum(waits)/len(waits) if waits else None,
                competing_work_unserved_minutes=int(active.unserved_work_minutes.sum()),
                review_gated_planning_mae=active.planning_error.mean()))
    return pd.DataFrame(records), pd.DataFrame(daily_records)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    summary, daily = run(args.data_dir)
    out = args.data_dir / "results"
    summary.to_csv(out / "step5_scale_summary.csv", index=False)
    daily.to_csv(out / "step5_scale_daily.csv", index=False)
    print("STEP 5 COMPLETE | Pilot reproduction checks passed")
    for policy, group in summary.groupby("manager_policy", sort=False):
        print(f"\nManager policy: {policy}")
        print("Stores | Local misses (%) | Support escalations | Support misses (%)")
        for r in group.itertuples(index=False):
            pct = f"{r.support_miss_pct:.2f}" if pd.notna(r.support_miss_pct) else "N/A"
            print(f"{r.active_stores:6} | {r.local_miss_pct:15.2f} | "
                  f"{r.support_escalations:19} | {pct}")
    print("\nOutputs: results/step5_scale_summary.csv and step5_scale_daily.csv")
    print("Same horizon per size; not a timed rollout or validated readiness threshold.")


if __name__ == "__main__":
    main()
