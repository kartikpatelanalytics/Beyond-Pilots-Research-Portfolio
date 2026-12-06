"""Beyond Pilots | Stage 4: deadline-based decision governance.

Compare unconditional forecast use with a review-gated decision on the same
five pilot stores. Fallback is a frozen weekday mean from warm-up history.
Completing a review is not evidence that an error was detected or corrected.
Support escalations in stage 3 occur after the original deadline, and cannot
authorize the current decision. All results are synthetic, not hypothesis tests.
"""
from argparse import ArgumentParser
from pathlib import Path

import pandas as pd


def choose(forecast, fallback, reviewed, governance):
    if governance == "unconditional":
        return forecast, "forecast"
    if governance == "review_gated":
        return (forecast, "forecast") if reviewed else (fallback, "fallback")
    raise ValueError("Unknown governance rule")


def self_test():
    assert choose(100, 80, False, "unconditional") == (100, "forecast")
    assert choose(100, 80, False, "review_gated") == (80, "fallback")
    assert choose(100, 80, True, "review_gated") == (100, "forecast")


def run(data_dir):
    out = data_dir / "results"
    forecasts = pd.read_csv(out / "step1_pilot_forecasts.csv")
    reviews = pd.read_csv(out / "step2_manager_events.csv")
    support = pd.read_csv(out / "step3_support_events.csv")
    calendar = pd.read_csv(data_dir / "calendar.csv")
    daily = pd.read_csv(data_dir / "store_days.csv", usecols=[
        "store_id", "date", "potential_meal_demand"])
    pilot = set(forecasts.store_id)
    if len(pilot) != 5:
        raise ValueError("Expected five pilot stores")
    # Baseline trained only on pre-experiment open days, never today's demand.
    warmup = daily.loc[daily.store_id.isin(pilot)].merge(
        calendar[["date", "day_of_week", "phase", "open_day"]],
        on="date", validate="many_to_one")
    warmup = warmup.loc[warmup.phase.eq("warmup") & warmup.open_day.eq(1)]
    fallback = warmup.groupby(["store_id", "day_of_week"])["potential_meal_demand"].mean()
    fallback = fallback.round().astype(int).rename("fallback_meals").reset_index()
    rows = reviews[["date", "store_id", "policy", "review_completed_by_deadline",
                    "review_missed"]].merge(
        forecasts[["date", "store_id", "forecast_meals", "simulated_demand_meals"]],
        on=["date", "store_id"], validate="many_to_one").merge(
        calendar[["date", "day_of_week"]], on="date", validate="many_to_one").merge(
        fallback, on=["store_id", "day_of_week"], how="left", validate="many_to_one")
    if rows.fallback_meals.isna().any() or len(rows) != len(forecasts) * 2:
        raise ValueError("Missing or duplicate pilot governance inputs")
    if rows.duplicated(["date", "store_id", "policy"]).any():
        raise ValueError("Duplicate manager decisions")
    assert (rows.review_completed_by_deadline + rows.review_missed == 1).all()
    # Post-deadline support is evidence of escalation only, not current-day approval.
    nominal = support.loc[support.scenario.eq("nominal")]
    expected = set(rows.loc[rows.review_missed.eq(1), ["date", "store_id", "policy"]]
                   .itertuples(index=False, name=None))
    received = set(nominal[["date", "store_id", "policy"]].itertuples(index=False, name=None))
    if expected != received or len(nominal) != len(expected):
        raise ValueError("Stage 3 escalation records do not match missed reviews")

    decisions = []
    for r in rows.itertuples(index=False):
        for rule in ("unconditional", "review_gated"):
            quantity, source = choose(int(r.forecast_meals), int(r.fallback_meals),
                                      bool(r.review_completed_by_deadline), rule)
            # Realized demand is revealed only for evaluation, after the decision.
            actual = int(r.simulated_demand_meals)
            decisions.append(dict(date=r.date, store_id=r.store_id, manager_policy=r.policy,
                governance=rule, review_completed_by_deadline=r.review_completed_by_deadline,
                post_deadline_escalation=r.review_missed, forecast_meals=r.forecast_meals,
                fallback_meals=r.fallback_meals, decision_source=source,
                planned_meals=quantity, simulated_demand_meals=actual,
                unreviewed_forecast_used=int(source == "forecast" and r.review_missed == 1),
                fallback_used=int(source == "fallback"),
                absolute_planning_error=abs(quantity-actual),
                excess_planned_meals=max(quantity-actual,0),
                insufficient_planned_meals=max(actual-quantity,0)))
    detail = pd.DataFrame(decisions)
    summary = detail.groupby(["manager_policy", "governance"], sort=False).agg(
        decisions=("decision_source", "size"),
        unreviewed_forecasts_used=("unreviewed_forecast_used", "sum"),
        fallback_decisions=("fallback_used", "sum"),
        mean_absolute_planning_error=("absolute_planning_error", "mean"),
        excess_planned_meals=("excess_planned_meals", "sum"),
        insufficient_planned_meals=("insufficient_planned_meals", "sum")).reset_index()
    assert (summary.loc[summary.governance.eq("review_gated"), "unreviewed_forecasts_used"] == 0).all()
    return detail, summary


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    self_test()
    detail, summary = run(args.data_dir)
    out = args.data_dir / "results"
    detail.to_csv(out / "step4_governance_events.csv", index=False)
    summary.to_csv(out / "step4_governance_summary.csv", index=False)
    print("STEP 4 COMPLETE")
    for r in summary.itertuples(index=False):
        print(f"{r.manager_policy} | {r.governance}: "
              f"{r.unreviewed_forecasts_used} unreviewed forecasts used; "
              f"{r.fallback_decisions} fallbacks; "
              f"planning MAE = {r.mean_absolute_planning_error:.2f} meals")
    print("Outputs: results/step4_governance_events.csv and step4_governance_summary.csv")
    print("Synthetic decision rules, not validated safety controls; all internal checks passed.")


if __name__ == "__main__":
    main()
