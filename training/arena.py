"""Evaluate the production sampler in real tournaments with matched seeds."""

import argparse
import json
from array import array
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from math import sqrt
from pathlib import Path
from statistics import mean, stdev
from time import perf_counter, perf_counter_ns

from backend.poker.agents.randomness import decision_seed
from backend.poker.agents.v2.actions import valid
from backend.poker.engine import Game
from backend.poker.engine.line import decisions
from backend.poker.engine.settings import STYLES

from .opponents import FIXED, decide, warm
from .provenance import measured_inputs, verify_inputs


@dataclass
class Stats:
    values: Counter = field(default_factory=Counter)
    times: array = field(default_factory=lambda: array("I"))
    by_seed: dict = field(default_factory=dict)

    def add(self, other, seed):
        self.values.update(other.values)
        self.times.extend(other.times)
        self.by_seed.setdefault(seed, Counter()).update(other.values)

    def summary(self):
        v = self.values
        times = sorted(self.times)

        def ratio(key, base, m=100):
            return round(m * v[key] / v[base], 4) if v[base] else None

        def timing(p):
            return (
                round(times[min(len(times) - 1, int(len(times) * p))] / 1000, 4)
                if times
                else None
            )

        seeds = {
            str(k): dict(
                rank=s["rank"] / s["entrants"],
                bb100=100 * s["bb"] / s["hands"],
                wins=s["wins"],
            )
            for k, s in self.by_seed.items()
        }
        rank = [s["rank"] for s in seeds.values()]
        gains = [s["bb100"] for s in seeds.values()]
        return dict(
            games=v["games"],
            hands=v["hands"],
            entrants=v["entrants"],
            decisions=v["actions"],
            mean_rank=ratio("rank", "entrants", 1),
            win_pct=ratio("wins", "entrants"),
            bb100=ratio("bb", "hands"),
            vpip=ratio("vpip", "hands"),
            pfr=ratio("pfr", "hands"),
            threebet=ratio("3b", "3b_opp"),
            allin=ratio("shove", "shove_opp"),
            allin_per_action=ratio("shove", "actions"),
            call_pct=ratio("call", "price"),
            raise_pct=ratio("raise", "actions"),
            illegal=ratio("illegal", "actions"),
            fallback=ratio("fallback", "decisions"),
            missing=ratio("unmapped", "decisions"),
            median_ms=timing(0.5),
            p95_ms=timing(0.95),
            p99_ms=timing(0.99),
            max_ms=timing(1),
            over100=sum(t > 100000 for t in times),
            rank_sd=round(stdev(rank), 4) if len(rank) > 1 else None,
            bb100_sd=round(stdev(gains), 4) if len(gains) > 1 else None,
            counts=dict(v),
            seeds=seeds,
        )


def hand_stats(g, scores):
    # Opportunity denominators match the definitions used by the career screen.
    start = [s.chips + s.paid - s.won for s in g.seats]
    vpip = set()
    pfr = set()
    for d in decisions(start, g.events, g.sb, g.big):
        i = d.actor
        c = scores[i].values
        if not d.street:
            if d.paid:
                vpip.add(i)
            if d.attack:
                pfr.add(i)
            if d.number == 2 and d.legal["minimum"] is not None:
                c["3b_opp"] += 1
                c["3b"] += int(d.full)
        c["shove"] += int(d.move == "All in")
        c["shove_opp"] += int(d.legal["allin"])
        c["call"] += int(d.flat)
        c["price"] += int(d.legal["fold"])
        c["raise"] += int(d.attack)
    for i, seat in enumerate(g.seats):
        if not seat.hole:
            continue
        c = scores[i].values
        c["hands"] += 1
        c["bb"] += (seat.won - seat.paid) / g.big
        c["vpip"] += int(i in vpip)
        c["pfr"] += int(i in pfr)


def tournament(job):
    group, labels, seed, shift = job
    n = len(labels)
    labels = labels[shift:] + labels[:shift]
    g = Game(dict(stack=20000, small=100, interval=20, bots=["normal"] * (n - 1)), seed)
    scores = [Stats() for _ in labels]
    for _ in range(10000):
        if g.done:
            hand_stats(g, scores)
            if len(g.alive()) == 1:
                break
            g.start()
            continue
        i = g.actor
        v = g.view(i)
        stats = scores[i]
        counter = stats.values
        step = decision_seed(seed, g.hand, len(g.events))
        start = perf_counter_ns()
        choice = decide(labels[i], v, step, counter)
        elapsed = (perf_counter_ns() - start) // 1000
        stats.times.append(elapsed)
        counter["actions"] += 1
        if not valid(v, choice):
            counter["illegal"] += 1
            raise AssertionError((job, choice, g.events, v["legal"]))
        g.act(*choice)
        g.validate()
    else:
        raise AssertionError(("did not finish", job))
    ties = Counter(s.rank for s in g.seats)
    results = {}
    for label, seat, s in zip(labels, g.seats, scores, strict=True):
        c = s.values
        c["wins"] += int(seat.rank == 0)
        c["rank"] += (seat.rank or 1) + (ties[seat.rank] - 1) / 2
        c["entrants"] += 1
        c["fallback"] = c["unmapped"] + c["remapped"]
        total = results.setdefault(label, Stats())
        total.values.update(c)
        total.times.extend(s.times)
        total.values["games"] = 1
    return group, seed, results


def cases(kinds, count, offset):
    for seed in range(offset, offset + count):
        if "B" in kinds:
            for fixed in FIXED:
                for version in ("v1", "v2"):
                    for shift in range(6):
                        # Distinguish the measured legacy seat from a legacy opponent.
                        hero = "v1/hero" if version == "v1" else version
                        yield (
                            "B_" + fixed + "_" + version,
                            [hero] + [fixed] * 5,
                            seed,
                            shift,
                        )
        if "C" in kinds:
            for n in (2, 6, 8):
                for shift in range(n):
                    yield f"C_{n}", ["v2"] * (n // 2) + ["v1"] * (n // 2), seed, shift
        if "D" in kinds:
            for shift in range(8):
                yield "D_styles", ["v2/normal/" + k for k in STYLES], seed, shift
            modes = ["v2/" + k + "/balanced" for k in ("easy", "normal", "hard")]
            for shift in range(3):
                yield "D_levels", modes * 2, seed, shift
        if "E" in kinds:
            for shift in range(3):
                yield (
                    "E_budget",
                    ["v2/hard/balanced/" + str(b) for b in [32, 64, 112]] * 2,
                    seed,
                    shift,
                )


def compare(new, old):
    keys = sorted(new["seeds"])

    def metric(key):
        delta = [new["seeds"][k][key] - old["seeds"][k][key] for k in keys]
        avg = mean(delta)
        half = 1.96 * stdev(delta) / sqrt(len(delta)) if len(delta) > 1 else 0
        return dict(
            mean=round(avg, 5),
            low=round(avg - half, 5),
            high=round(avg + half, 5),
            n=len(delta),
        )

    return {k: metric(k) for k in ("rank", "bb100")}


def evaluate(kinds, count, offset, jobs):
    inputs = measured_inputs()
    start = perf_counter()
    output = defaultdict(lambda: defaultdict(Stats))
    tasks = list(cases(kinds, count, offset))
    with ProcessPoolExecutor(max_workers=jobs, initializer=warm) as pool:
        for k, (group, seed, data) in enumerate(
            pool.map(tournament, tasks, chunksize=1), 1
        ):
            for label, result in data.items():
                output[group][label].add(result, seed)
            if k % max(1, len(tasks) // 10) == 0:
                print(k, len(tasks), round(perf_counter() - start, 1), flush=True)
    results = {
        g: {label: v.summary() for label, v in spec.items()}
        for g, spec in output.items()
    }
    deltas = {}
    for group, vals in results.items():
        if group.startswith("C_"):
            deltas[group] = compare(vals["v2"], vals["v1"])
    if "B" in kinds:
        for fixed in FIXED:
            deltas["B_" + fixed] = compare(
                results[f"B_{fixed}_v2"]["v2"], results[f"B_{fixed}_v1"]["v1/hero"]
            )
    verify_inputs(inputs)
    return dict(
        inputs=inputs,
        kinds=kinds,
        seeds=count,
        first_seed=offset,
        jobs=jobs,
        games=len(tasks),
        config=dict(stack=20000, small=100, interval=20),
        seconds=round(perf_counter() - start, 2),
        groups=results,
        paired=deltas,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--groups", default="BCD")
    p.add_argument("--seeds", type=int, default=12)
    p.add_argument("--offset", type=int, default=67000)
    p.add_argument("--jobs", type=int, default=6)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    if set(args.groups) - set("BCDE") or args.seeds < 1:
        p.error("invalid evaluation")
    result = evaluate(args.groups, args.seeds, args.offset, args.jobs)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temp = args.output.with_suffix(".tmp")
    temp.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    temp.replace(args.output)
    print("Finished", result["games"], result["seconds"], flush=True)
