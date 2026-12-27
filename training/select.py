"""Pilot study, equal training budgets for three supported discretizations."""

import argparse
import json
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import mean

from backend.poker.agents.v2.game import BUCKETS, CAPS

from .solve import gap, solve


def run(job):
    n, cap, count, seed = job
    t = time.perf_counter()
    rows = solve(("R", cap, n, count, seed))
    coverage = [r for line in rows.values() for r in line]
    return dict(
        buckets=n,
        cap=cap,
        samples=count,
        seed=seed,
        seconds=round(time.perf_counter() - t, 3),
        coverage=round(sum(bool(row) for row in coverage) / len(coverage), 5),
        gap=round(gap(rows, n, cap), 6),
    )


def study(count, seeds, jobs):
    t = time.perf_counter()
    tasks = [
        (n, cap, count, seed + cap * 101)
        for seed in seeds
        for cap in reversed(CAPS)
        for n in BUCKETS
    ]
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        details = []
        for row in pool.map(run, tasks):
            print(row, flush=True)
            details.append(row)
    scores = {
        n: round(mean(row["gap"] for row in details if row["buckets"] == n), 6)
        for n in BUCKETS
    }
    return dict(
        jobs=jobs,
        seconds=round(time.perf_counter() - t, 2),
        mean_gap=scores,
        choice=min(scores, key=scores.get),
        details=details,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--samples", type=int, default=300000)
    p.add_argument("--jobs", type=int, default=6)
    p.add_argument("--output", default="training/reports/buckets.json")
    a = p.parse_args()
    result = study(a.samples, [2301, 4849], a.jobs)
    dest = Path(a.output)
    dest.parent.mkdir(exist_ok=True, parents=True)
    dest.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(result["mean_gap"], result["choice"], result["seconds"], flush=True)
