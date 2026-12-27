"""Standard offline training and table validation; no history or network access."""

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from time import perf_counter

from backend.poker.agents.v2.bundle import FILE, validate
from backend.poker.agents.v2.game import BUCKETS, CAPS, manifest
from backend.poker.agents.v2.ranks import HANDS

from .preflop import estimate
from .solve import gap, solve


def train(buckets, river, turn, preflop, seed, jobs):
    start = perf_counter()
    settings = dict(
        buckets=buckets, river=river, turn=turn, preflop_samples=preflop, seed=seed
    )
    rows = {}
    with ProcessPoolExecutor(max_workers=jobs) as workers:
        # A whole abstract subgame uses one private RNG and regret accumulator.
        tasks = [
            (
                m,
                c,
                buckets,
                river if m == "R" else turn,
                seed + 101 * c + (1307 if m == "T" else 0),
            )
            for m in ("R", "T")
            for c in reversed(CAPS)
        ]
        futures = [workers.submit(solve, t) for t in tasks]
        equities = workers.map(estimate, [(k, preflop, seed) for k in sorted(HANDS)])
        for task, future in zip(tasks, futures, strict=True):
            rows.update(future.result())
            print(task[:2], "complete", round(perf_counter() - start, 2), flush=True)
        rates = dict(equities)
    bundle = validate(dict(**manifest(), **settings, rows=rows, preflop=rates))
    elapsed = perf_counter() - start
    checks = {cap: round(gap(rows, buckets, cap), 7) for cap in CAPS}
    coverage = {
        m: {
            "total": sum(len(row) for k, row in rows.items() if k.startswith(m)),
            "observed": sum(
                1 for k, row in rows.items() if k.startswith(m) for r in row if r
            ),
        }
        for m in ("R", "T")
    }
    return bundle, dict(
        **settings,
        jobs=jobs,
        training_seconds=round(elapsed, 3),
        final_street_br=checks,
        coverage=coverage,
        validation_included_seconds=round(perf_counter() - start, 3),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--buckets", type=int, default=24, choices=BUCKETS)
    p.add_argument("--river", type=int, default=4000000)
    p.add_argument("--turn", type=int, default=1800000)
    p.add_argument("--preflop", type=int, default=32768)
    p.add_argument("--seed", type=int, default=8156)
    p.add_argument("--jobs", type=int, default=6)
    p.add_argument("--output", type=Path, default=FILE)
    p.add_argument(
        "--report", type=Path, default=Path("training/reports/training.json")
    )
    a = p.parse_args()
    if min(a.turn, a.river, a.preflop, a.jobs) < 1:
        p.error("training budgets must be positive")
    bundle, details = train(a.buckets, a.river, a.turn, a.preflop, a.seed, a.jobs)
    text = json.dumps(bundle, separators=(",", ":"), allow_nan=False, sort_keys=True)
    details["bytes"] = len(text.encode("utf-8"))
    total_bytes = details["bytes"] + (FILE.parents[1] / "policy.json").stat().st_size
    if total_bytes > 100_000_000 or details["validation_included_seconds"] > 1800:
        raise RuntimeError("超出发布预算，保留原表")
    a.output.parent.mkdir(parents=True, exist_ok=True)
    tmp = a.output.with_suffix(".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(a.output)
    a.report.parent.mkdir(parents=True, exist_ok=True)
    a.report.write_text(json.dumps(details, indent=2) + "\n", encoding="utf-8")
    print(details, flush=True)
