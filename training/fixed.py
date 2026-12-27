"""Common visible fixtures and common decision panels. No full-hand labels are inferred."""

import argparse
from collections import Counter
from pathlib import Path
from time import perf_counter_ns

from backend.poker.agents.v2.actions import valid
from backend.poker.agents.v2.policy import distribution
from backend.poker.engine.settings import LOCAL_MODES, STYLES

from .fixtures import examples, panels
from .opponents import decide, warm
from .provenance import measured_inputs, save_study


def price_flags(v, choice):
    move, target = choice
    top = v["top"]
    shove = (
        move == "allin"
        or (move == "call" and v["legal"]["call"] == v["seats"][v["actor"]]["chips"])
        or (move == "raise" and target == v["legal"]["maximum"])
    )
    attack = move == "raise" or (shove and v["legal"]["maximum"] > top)
    flat = not attack and move in ("call", "allin")
    return attack, flat, shove


def probes(repeats):
    rows = {}
    for name, v in examples():
        rows[name] = {}
        for model in ("v1", "v2"):
            times = []
            stats = Counter()
            actions = Counter()
            totals = Counter()
            for i in range(repeats):
                t = perf_counter_ns()
                choice = decide(model, v, f"fixture/{name}/{i}", stats)
                times.append((perf_counter_ns() - t) / 1e6)
                if not valid(v, choice):
                    stats["illegal"] += 1
                move, target = choice
                attack, flat, shove = price_flags(v, choice)
                actions["allin" if shove else move] += 1
                if attack:
                    totals[
                        str(target if move != "allin" else v["legal"]["maximum"])
                    ] += 1
            rows[name][model] = dict(
                actions=dict(actions),
                targets=dict(totals),
                n=repeats,
                counts=dict(stats),
                p50_ms=round(sorted(times)[repeats // 2], 4),
                p95_ms=round(sorted(times)[int(repeats * 0.95)], 4),
            )
    return rows


def fixed_comparison(views, mode, style):
    stats = Counter()
    sums = Counter()
    for index, v in enumerate(views):
        mix, _ = distribution({**v, "style": style}, mode, 310000 + index, stats=stats)
        for choice, p in mix.items():
            assert valid(v, choice)
            attack, flat, shove = price_flags(v, choice)
            sums["VPIP"] += p * int(not v["street"] and (attack or flat))
            sums["PFR"] += p * int(not v["street"] and attack)
            sums["raise"] += p * attack
            sums["post"] += p * int(v["street"] > 0 and attack)
            sums["call"] += p * flat
            sums["allin"] += p * shove
        sums["pre"] += int(not v["street"])
        sums["price"] += int(v["legal"]["call"] > 0)
    n = len(views)
    result = {
        k: round(100 * sums[k] / d, 4)
        for k, d in [
            ("VPIP", sums["pre"]),
            ("PFR", sums["pre"]),
            ("raise", n),
            ("post", n - sums["pre"]),
            ("call", sums["price"]),
            ("allin", n),
        ]
    }
    return dict(
        points=n, pre=sums["pre"], price=sums["price"], counts=dict(stats), **result
    )


def run(count, panel_count):
    warm()
    a = probes(count)
    views = list(panels(panel_count))
    styles = {k: fixed_comparison(views, "normal", k) for k in STYLES}
    levels = {k: fixed_comparison(views, k, "balanced") for k in LOCAL_MODES}
    print("Decision points", len(views))
    return dict(A=a, styles=styles, levels=levels, source_hands=panel_count)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--samples", type=int, default=512)
    ap.add_argument("--hands", type=int, default=128)
    ap.add_argument("--output", type=Path, default=Path("training/reports/fixed.json"))
    args = ap.parse_args()
    inputs = measured_inputs("fixed")
    result = run(args.samples, args.hands)
    save_study(args.output, "fixed", inputs, result)
    print("Fixtures and style panels complete.")
