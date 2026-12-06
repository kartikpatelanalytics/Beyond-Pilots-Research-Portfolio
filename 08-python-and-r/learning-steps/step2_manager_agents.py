"""Beyond Pilots | Stage 2: local manager review capacity prototype.

Reads the same five pilot forecasts produced by step1_store_agents.py.
Two hypothetical task-priority rules use identical staff and workloads.
No error detection, execution, safety assessment or hypothesis testing yet.
"""
from argparse import ArgumentParser
from dataclasses import dataclass
from pathlib import Path
from math import ceil

import pandas as pd

# Explicit illustrative assumptions, NOT empirical estimates.
# A normal operating workload requires 30 minutes of competing manager work.
# This overlaps the review window; shortages increase work per frontline worker.
NORMAL_OPERATION_MINUTES = 30
ZERO_FRONTLINE_OPERATION_MINUTES = 60


@dataclass
class ManagerTeam:
    """Local managers with individual non-overlapping time budgets."""
    available: list

    def do_operations(self, requested):
        # Interruptible operational work; allocate to managers with spare time.
        completed = 0
        for i in range(len(self.available)):
            work = min(requested - completed, self.available[i])
            self.available[i] -= work
            completed += work
            if completed == requested:
                break
        return completed

    def do_review(self, effort):
        # One review must fit in a single manager's remaining budget.
        if not self.available:
            return False
        i = max(range(len(self.available)), key=self.available.__getitem__)
        if self.available[i] < effort:
            return False
        self.available[i] -= effort
        return True


def schedule(n_managers, budget_each, operation_demand, review_effort, policy):
    team = ManagerTeam([budget_each] * n_managers)
    if policy == "review_first":
        reviewed = team.do_review(review_effort)
        operation_done = team.do_operations(operation_demand)
    elif policy == "operations_first":
        operation_done = team.do_operations(operation_demand)
        reviewed = team.do_review(review_effort)
    else:
        raise ValueError(f"Unknown policy: {policy}")
    used = operation_done + review_effort * int(reviewed)
    assert used + sum(team.available) == n_managers * budget_each
    return dict(review_completed_by_deadline=int(reviewed),
                review_missed=int(not reviewed),
                operation_minutes_completed=operation_done,
                operation_minutes_unserved=operation_demand - operation_done,
                remaining_minutes=sum(team.available))


def run(data_dir):
    forecasts = pd.read_csv(data_dir / "results" / "step1_pilot_forecasts.csv")
    daily = pd.read_csv(data_dir / "store_days.csv", usecols=[
        "store_id", "date", "frontline_staff_present", "managers_present",
        "nominal_review_minutes_available"])
    stores = pd.read_csv(data_dir / "stores.csv", usecols=[
        "store_id", "baseline_meals", "scheduled_operational_staff",
        "review_minutes_per_manager_nominal"])
    assumptions = pd.read_csv(data_dir / "assumptions.csv").set_index("parameter")
    effort = int(assumptions.loc["review_effort_minutes", "baseline"])
    deadline = int(assumptions.loc["review_deadline_minutes", "baseline"])
    # The first deadline-length window is simplified: each present manager can
    # devote up to min(nominal allowance, deadline) minutes to review OR
    # competing duties. All tasks ready at time zero. No exact timing modeled.
    rows = forecasts[["date", "store_id", "forecast_meals"]].merge(
        daily, on=["store_id", "date"], how="left", validate="one_to_one").merge(
        stores, on="store_id", how="left", validate="many_to_one")
    if rows.isna().any().any():
        raise ValueError("Missing matched staffing or forecast inputs")
    if rows.empty or rows.store_id.nunique() != 5:
        raise ValueError("Expected five pilot stores")
    results = []
    for row in rows.itertuples(index=False):
        workers, managers = int(row.frontline_staff_present), int(row.managers_present)
        allowance = int(row.review_minutes_per_manager_nominal)
        assert managers * allowance == row.nominal_review_minutes_available
        budget_each = min(allowance, deadline)
        # Decision-time info only; actual same-day potential demand not used.
        if workers == 0:
            pressure = None  # undefined, not zero or infinity
            operations = ZERO_FRONTLINE_OPERATION_MINUTES
        else:
            normal_meals_per_worker = row.baseline_meals / row.scheduled_operational_staff
            pressure = (row.forecast_meals / workers) / normal_meals_per_worker
            operations = ceil(NORMAL_OPERATION_MINUTES * pressure)
        for policy in ("operations_first", "review_first"):
            results.append(dict(
                date=row.date, store_id=row.store_id, policy=policy,
                forecast_meals=row.forecast_meals,
                frontline_staff_present=workers, managers_present=managers,
                zero_frontline_capacity=int(workers == 0),
                zero_manager_capacity=int(managers == 0),
                expected_workload_ratio=pressure,
                review_window_budget_minutes=managers * budget_each,
                review_effort_minutes=effort, review_deadline_minutes=deadline,
                competing_operation_minutes_requested=operations,
                **schedule(managers, budget_each, operations, effort, policy)))
    result = pd.DataFrame(results)
    summary = result.groupby("policy", sort=False).agg(
        review_requests=("review_missed", "size"),
        reviews_completed=("review_completed_by_deadline", "sum"),
        reviews_missed=("review_missed", "sum"),
        unserved_operation_minutes=("operation_minutes_unserved", "sum"),
        zero_manager_days=("zero_manager_capacity", "sum")).reset_index()
    summary["missed_review_pct"] = 100 * summary.reviews_missed / summary.review_requests
    return result, summary


def self_test():
    # One manager, 30 minutes, 25 minutes operations and 10 minutes review.
    a = schedule(1, 30, 25, 10, "operations_first")
    b = schedule(1, 30, 25, 10, "review_first")
    assert a["review_missed"] == 1 and a["operation_minutes_unserved"] == 0
    assert b["review_missed"] == 0 and b["operation_minutes_unserved"] == 5
    for policy in ("operations_first", "review_first"):
        a = schedule(0, 30, 25, 10, policy)
        assert a["review_missed"] == 1 and a["operation_minutes_unserved"] == 25
        a = schedule(2, 5, 0, 10, policy)
        assert a["review_missed"] == 1  # cannot split one review across managers
        a = schedule(1, 30, 20, 10, policy)
        assert a["review_missed"] == 0 and a["remaining_minutes"] == 0


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    self_test()
    result, summary = run(args.data_dir)
    out = args.data_dir / "results"
    out.mkdir(exist_ok=True)
    result.to_csv(out / "step2_manager_events.csv", index=False)
    summary.to_csv(out / "step2_manager_summary.csv", index=False)
    print("STEP 2 COMPLETE")
    for row in summary.itertuples(index=False):
        print(f"{row.policy}: {row.reviews_missed}/{row.review_requests} "
              f"reviews missed ({row.missed_review_pct:.2f}%)")
        print(f"  Unserved competing work: {row.unserved_operation_minutes} minutes")
    print("Outputs: results/step2_manager_events.csv and step2_manager_summary.csv")
    print("Illustrative assumptions; priority rules are not validated governance policies.")


if __name__ == "__main__":
    main()
