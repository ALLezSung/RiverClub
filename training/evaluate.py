"""Rotated seats, common shuffles. python -m training.evaluate --games 12"""

import argparse
import json
from collections import Counter, defaultdict
from statistics import mean
from time import perf_counter

from backend.poker.agents.local import choose
from backend.poker.engine import Game


def evaluate(games):
    results = {}
    for n in (2, 6, 8):
        ranks = defaultdict(list)
        times = []
        stats = Counter()
        for seed in range(games):
            for shift in range(3):
                g = Game(
                    dict(
                        stack=20000, small=100, interval=20, bots=["normal"] * (n - 1)
                    ),
                    seed,
                )
                for i, s in enumerate(g.seats):
                    s.mode = ["easy", "normal", "hard"][(i + shift) % 3]
                for step in range(10000):
                    if g.done:
                        if len(g.alive()) == 1:
                            break
                        g.start()
                    if not g.done:
                        view = g.view(g.actor)
                        t = perf_counter()
                        action = choose(
                            view,
                            g.seats[g.actor].mode,
                            seed * 100000 + step,
                            stats=stats,
                        )
                        times.append((perf_counter() - t) * 1000)
                        g.act(*action)
                        g.validate()
                else:
                    raise AssertionError("no champion")
                # Use midranks so a shared finish cannot inflate the benchmark.
                ties = Counter(s.rank for s in g.seats)
                for s in g.seats:
                    ranks[s.mode].append((s.rank or 1) + (ties[s.rank] - 1) / 2)
        results[n] = {
            "games": games * 3,
            "samples": dict(stats),
            "p95_ms": round(sorted(times)[int(0.95 * len(times))], 2),
            "results": {
                m: dict(seats=len(x), mean_rank=round(mean(x), 2), wins=x.count(1))
                for m, x in ranks.items()
            },
        }
        print(n, results[n], flush=True)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--games", default=12, type=int)
    parser.add_argument("--output")
    args = parser.parse_args()
    report = json.dumps(evaluate(args.games), indent=2)
    if args.output:
        from pathlib import Path

        Path(args.output).write_text(report + "\n", encoding="utf8")
    else:
        print(report)
