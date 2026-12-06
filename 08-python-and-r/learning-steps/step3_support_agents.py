"""Beyond Pilots | Stage 3: regional shared support capacity prototype.

Escalate missed local reviews at their original deadline. Track a separate
support response window; never count these requests as timely local reviews.
Pilot-only workload, independent days, no background tickets or carryover.
This is an illustrative capacity exercise, not a safety or hypothesis test.
"""
from argparse import ArgumentParser
from heapq import heapify, heappop, heappush
from pathlib import Path

import pandas as pd

# Illustrative additional response target; not a validated safety threshold.
SUPPORT_RESPONSE_MINUTES = 60


def queue(arrivals, specialists, productive_minutes, effort):
    """FCFS, deterministic tie break, non-preemptive within one daily shift."""
    available = [(0, i) for i in range(specialists)]
    heapify(available)
    events = []
    for arrival, store in sorted(arrivals):
        due = arrival + SUPPORT_RESPONSE_MINUTES
        if not available or max(arrival, available[0][0]) + effort > productive_minutes:
            events.append((store, arrival, due, None, None, None, False))
            continue
        free, worker = heappop(available)
        start = max(arrival, free)
        finish = start + effort
        heappush(available, (finish, worker))
        events.append((store, arrival, due, start, finish, start - arrival, finish <= due))
    return events


def self_test():
    burst = [(0, f"S{i}") for i in range(5)]
    one = queue(burst, 1, 360, 20)
    two = queue(burst, 2, 360, 20)
    assert sum(x[-1] for x in one) == 3
    assert sum(x[-1] for x in two) == 5
    assert one[-1][5] == 80
    assert queue([(60, "S")], 1, 70, 20)[0][4] is None
    assert queue([(60, "S")], 0, 360, 20)[0][4] is None


def run(data_dir):
    events = pd.read_csv(data_dir / "results" / "step2_manager_events.csv")
    stores = pd.read_csv(data_dir / "stores.csv", usecols=["store_id", "pool_id"])
    pools = pd.read_csv(data_dir / "support_pools.csv").set_index("pool_id")
    assumptions = pd.read_csv(data_dir / "assumptions.csv").set_index("parameter")
    effort = int(assumptions.loc["central_service_effort_minutes", "baseline"])
    if effort <= 0:
        raise ValueError("Support effort must be positive")
    if events.duplicated(["date", "store_id", "policy"]).any() or events.store_id.nunique() != 5:
        raise ValueError("Expected unique events for five pilot stores")
    missed = events.loc[events.review_missed.eq(1)].merge(
        stores, on="store_id", how="left", validate="many_to_one")
    if missed.pool_id.isna().any() or not set(missed.pool_id).issubset(pools.index):
        raise ValueError("Missing support pool assignments")

    rows = []
    for (policy, day, pool), batch in missed.groupby(["policy", "date", "pool_id"]):
        roster = pools.loc[pool]
        arrivals = [(int(r.review_deadline_minutes), r.store_id)
                    for r in batch.itertuples(index=False)]
        for scenario, specialists in [
            ("nominal", int(roster.nominal_specialists)),
            ("one_specialist", min(1, int(roster.nominal_specialists))),
        ]:
            shift = int(roster.productive_minutes_per_specialist)
            for store, arrival, due, start, finish, wait, timely in queue(
                    arrivals, specialists, shift, effort):
                rows.append(dict(policy=policy, scenario=scenario, date=day,
                    pool_id=pool, store_id=store, available_specialists=specialists,
                    escalation_minute=arrival, support_due_minute=due,
                    support_start_minute=start, support_finish_minute=finish,
                    wait_minutes=wait, support_served=int(finish is not None),
                    support_timely=int(timely), original_review_missed=1))
    columns = ["policy", "scenario", "date", "pool_id", "store_id",
               "available_specialists", "escalation_minute", "support_due_minute",
               "support_start_minute", "support_finish_minute", "wait_minutes",
               "support_served", "support_timely", "original_review_missed"]
    detail = pd.DataFrame(rows, columns=columns)
    summary_rows = []
    for policy in sorted(events.policy.unique()):
        requests = int(events.loc[events.policy.eq(policy), "review_missed"].sum())
        for scenario in ("nominal", "one_specialist"):
            batch = detail.loc[detail.policy.eq(policy) & detail.scenario.eq(scenario)]
            assert len(batch) == requests
            served, timely = int(batch.support_served.sum()), int(batch.support_timely.sum())
            summary_rows.append(dict(policy=policy, scenario=scenario,
                escalations=requests, support_served=served,
                support_timely=timely, served_late=served-timely,
                unserved=requests-served, mean_wait_minutes=batch.wait_minutes.mean(),
                original_review_missed=requests))
    return detail, pd.DataFrame(summary_rows)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    self_test()
    detail, summary = run(args.data_dir)
    out = args.data_dir / "results"
    detail.to_csv(out / "step3_support_events.csv", index=False)
    summary.to_csv(out / "step3_support_summary.csv", index=False)
    print("STEP 3 COMPLETE")
    for row in summary.itertuples(index=False):
        print(f"{row.policy} | {row.scenario}: {row.escalations} escalations; "
              f"{row.support_timely} timely support responses; "
              f"{row.served_late} late; {row.unserved} unserved")
    print("Outputs: results/step3_support_events.csv and step3_support_summary.csv")
    print("Pilot-only workload; support response is not a timely original review.")
    print("All internal checks passed.")


if __name__ == "__main__":
    main()
