"""Beyond Pilots | Stage 1: chronological demand forecasting by store agents.

Run: python step1_store_agents.py
Place this file beside stores.csv, calendar.csv and store_days.csv.
Synthetic attendance-based demand; not a deployed AI or hypothesis test.
"""
from argparse import ArgumentParser
from collections import defaultdict, deque
from dataclasses import dataclass, field
from pathlib import Path
from statistics import mean

import pandas as pd

HISTORY_WEEKS = 4
PILOT_SIZE = 5


@dataclass
class StoreAgent:
    """Each store holds its own past observed demand."""
    store_id: str
    history: dict = field(default_factory=lambda: defaultdict(
        lambda: deque(maxlen=HISTORY_WEEKS)))

    def forecast(self, weekday):
        past = self.history[weekday]
        if len(past) < HISTORY_WEEKS:
            raise ValueError(f"{self.store_id}: insufficient warm-up history")
        return int(round(mean(past)))

    def observe(self, weekday, demand):
        # In this prototype, previous potential demand is assumed observable.
        self.history[weekday].append(int(demand))


def run_pilot(data_dir):
    stores = pd.read_csv(data_dir / "stores.csv")
    calendar = pd.read_csv(data_dir / "calendar.csv", parse_dates=["date"])
    daily = pd.read_csv(data_dir / "store_days.csv", parse_dates=["date"])
    pilot = stores.sort_values("rollout_rank").head(PILOT_SIZE)
    if len(pilot) != PILOT_SIZE or pilot.store_id.nunique() != PILOT_SIZE:
        raise ValueError("Expected five distinct pilot stores")
    agents = {sid: StoreAgent(sid) for sid in pilot.store_id}
    rows = daily[daily.store_id.isin(agents)].merge(
        calendar[["date", "day_of_week", "phase", "open_day"]],
        on="date", how="left", validate="many_to_one")
    if rows.duplicated(["store_id", "date"]).any() or rows.phase.isna().any():
        raise ValueError("Invalid store-date keys or missing calendar dates")
    if len(rows) != PILOT_SIZE * len(calendar):
        raise ValueError("Missing pilot store-days")
    rows = rows.sort_values(["date", "store_id"])
    results = []

    for date, day in rows.groupby("date", sort=True):
        open_rows = day[day.open_day == 1]
        # Forecast all stores BEFORE revealing today's realised demand.
        decisions = []
        for row in open_rows.itertuples(index=False):
            if row.phase == "experiment":
                predicted = agents[row.store_id].forecast(row.day_of_week)
                decisions.append((row, predicted))
        # At day's end, compare forecasts to actuals and update history.
        for row, predicted in decisions:
            actual = int(row.potential_meal_demand)
            results.append({
                "date": date.date().isoformat(),
                "store_id": row.store_id,
                "forecast_meals": predicted,
                "simulated_demand_meals": actual,
                "signed_error_meals": predicted - actual,
                "absolute_error_meals": abs(predicted - actual),
            })
        for row in open_rows.itertuples(index=False):
            agents[row.store_id].observe(row.day_of_week, row.potential_meal_demand)

    result = pd.DataFrame(results)
    expected = PILOT_SIZE * int(
        ((calendar.phase == "experiment") & (calendar.open_day == 1)).sum())
    if len(result) != expected or result.empty:
        raise ValueError("Unexpected experiment record count")
    return result


def self_test():
    agent = StoreAgent("test")
    for demand in (90, 100, 110, 100):
        agent.observe(0, demand)
    assert agent.forecast(0) == 100
    # A new observed demand affects only subsequent predictions.
    saved_prediction = agent.forecast(0)
    agent.observe(0, 200)
    assert saved_prediction == 100 and agent.forecast(0) == 128
    try:
        StoreAgent("empty").forecast(0)
    except ValueError:
        pass
    else:
        raise AssertionError("Insufficient history must not silently forecast")


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    self_test()
    result = run_pilot(args.data_dir)
    out = args.data_dir / "results"
    out.mkdir(exist_ok=True)
    result.to_csv(out / "step1_pilot_forecasts.csv", index=False)
    mae = result.absolute_error_meals.mean()
    print("STEP 1 COMPLETE")
    print(f"Pilot stores: {result.store_id.nunique()}")
    print(f"Forecast records: {len(result)}")
    print(f"Mean absolute forecast error: {mae:.2f} meals")
    print("Output: results/step1_pilot_forecasts.csv")
    print("Synthetic baseline only; no AI governance or hypothesis results yet.")


if __name__ == "__main__":
    main()
