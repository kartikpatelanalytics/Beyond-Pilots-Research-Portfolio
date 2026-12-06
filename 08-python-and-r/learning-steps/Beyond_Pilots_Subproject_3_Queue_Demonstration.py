"""Stage 1 teaching prototype: deterministic shared-support queue.

Synthetic demonstration, not a calibrated ABM or hypothesis test.
All requests have equal priority, service effort and relative deadlines.
The original due cohort includes requests completed after their deadline.
"""
from dataclasses import dataclass
from heapq import heapify, heappop, heappush


@dataclass(frozen=True)
class Store:
    store_id: int
    arrival_min: int


def simulate(stores, reviewers, effort=10, deadline=30):
    """FIFO, non-preemptive, identical reviewers; minutes from time zero."""
    if reviewers < 1 or effort <= 0 or deadline <= 0:
        raise ValueError("Require positive capacity, effort and deadline.")
    available = [(0, reviewer) for reviewer in range(reviewers)]
    heapify(available)
    rows = []
    for store in sorted(stores, key=lambda s: (s.arrival_min, s.store_id)):
        free_at, reviewer = heappop(available)
        start = max(store.arrival_min, free_at)
        finish = start + effort
        due = store.arrival_min + deadline
        heappush(available, (finish, reviewer))
        rows.append({
            "store": store.store_id,
            "arrival": store.arrival_min,
            "start": start,
            "finish": finish,
            "due": due,
            "wait": start - store.arrival_min,
            "late": finish > due,
        })
    return rows


def report(name, rows):
    n = len(rows)
    late = sum(row["late"] for row in rows)
    wait = sum(row["wait"] for row in rows) / n if n else None
    print(f"{name}: {late}/{n} late; mean wait = {wait} min")
    for row in rows:
        print(f'  Store {row["store"]}: arrival={row["arrival"]}, '
              f'start={row["start"]}, finish={row["finish"]}, '
              f'deadline={row["due"]}, late={row["late"]}')


if __name__ == "__main__":
    burst = [Store(i, 0) for i in range(1, 6)]
    spaced = [Store(i, (i-1)*10) for i in range(1, 6)]
    cases = [
        ("Spaced arrivals, 1 reviewer", simulate(spaced, 1)),
        ("Simultaneous arrivals, 1 reviewer", simulate(burst, 1)),
        ("Simultaneous arrivals, 2 reviewers", simulate(burst, 2)),
    ]
    assert sum(r["late"] for r in cases[0][1]) == 0
    assert sum(r["late"] for r in cases[1][1]) == 2
    assert sum(r["late"] for r in cases[2][1]) == 0
    assert simulate([], 1) == []
    for name, rows in cases:
        report(name, rows)
    print("All four internal checks passed.")
