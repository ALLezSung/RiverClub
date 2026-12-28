"""Independently check the committed v0.2 evaluation records and generated report.

Only checks existing files. Does not train or substitute new evidence for the
release samples. Run with python -m training.verify_release.
"""

from collections import Counter, defaultdict
from math import isclose, isfinite
from statistics import mean, stdev

from backend.poker.agents.registry import DEFAULT, resolve
from backend.poker.agents.v2 import bundle
from backend.poker.agents.v2.actions import valid
from backend.poker.agents.v2.game import BUCKETS, CAPS
from backend.poker.engine.settings import LOCAL_MODES, STYLES
from training.arena import cases, compare
from training.fixtures import examples, panels
from training.provenance import verify_inputs
from training.report import FIXTURES, OPP, ROOT, data, generate
from training.solve import gap


def check(ok, context):
    if not ok:
        raise ValueError("Invalid release evidence: " + str(context))


def check_counts(c, name):
    for field, value in c.items():
        if field in ("rank", "bb"):
            check(type(value) in (int, float) and isfinite(value), (name, field))
        else:
            check(type(value) is int and value >= 0, (name, field))


def check_choices(c, expected, name):
    check_counts(c, name)
    check(c["illegal"] == c["invalid_candidates"] == c["safety_fallback"] == 0, name)
    check(
        c["decisions"] == expected == c["exact"] + c["remapped"] + c["unmapped"], name
    )


def tournaments(result):
    verify_inputs(result["inputs"])
    planned = defaultdict(Counter)
    games = Counter()
    seeds = defaultdict(set)
    for group, labels, seed, _ in cases(
        result["kinds"], result["seeds"], result["first_seed"]
    ):
        planned[group].update(labels)
        games[group] += 1
        seeds[group].add(str(seed))
    check(result["games"] == sum(games.values()), "tournament count")
    check(
        result["config"] == dict(stack=20000, small=100, interval=20), "blind settings"
    )
    check(planned.keys() == result["groups"].keys(), "group list")
    counts = Counter()
    for group, entries in result["groups"].items():
        planned_seats = planned[group]
        check(planned_seats.keys() == entries.keys(), group)
        table_size = sum(planned_seats.values()) // games[group]
        totals = Counter()
        rank_per_seed = Counter()
        winners_per_seed = Counter()
        for label, row in entries.items():
            name = group + " " + label
            c = Counter(row["counts"])
            if not label.startswith(("v1", "v2")):
                check_counts(c, name)
            totals.update(c)
            counts.update(c)
            check(row["games"] == games[group] == c["games"], name)
            check(row["entrants"] == c["entrants"] == planned_seats[label], name)
            check(row["seeds"].keys() == seeds[group], name)
            check(c["actions"] == row["decisions"] and c["hands"] == row["hands"], name)
            check(sum(s["wins"] for s in row["seeds"].values()) == c["wins"], name)
            players = c["entrants"] // len(seeds[group])
            for key, record in row["seeds"].items():
                rank_per_seed[key] += record["rank"] * players
                winners_per_seed[key] += record["wins"]
                check(
                    isfinite(record["bb100"])
                    and type(record["wins"]) is int
                    and 0 <= record["wins"] <= players
                    and 1 <= record["rank"] <= table_size,
                    name,
                )
            check(
                isclose(
                    sum(x["rank"] * players for x in row["seeds"].values()), c["rank"]
                ),
                name,
            )
            for stat in ("rank", "bb100"):
                check(
                    round(stdev(x[stat] for x in row["seeds"].values()), 4)
                    == row[stat + "_sd"],
                    (name, stat),
                )
            check(
                0 <= c["pfr"] <= c["vpip"] <= c["hands"]
                and c["shove"] <= c["shove_opp"] <= c["actions"]
                and c["call"] <= c["price"] <= c["actions"]
                and c["call"] + c["raise"] <= c["actions"]
                and c["3b"] <= c["3b_opp"] <= c["actions"],
                (name, "opportunities"),
            )
            for field, numerator, denominator, scale in [
                ("win_pct", "wins", "entrants", 100),
                ("allin_per_action", "shove", "actions", 100),
                ("raise_pct", "raise", "actions", 100),
                ("illegal", "illegal", "actions", 100),
                ("missing", "unmapped", "decisions", 100),
                ("mean_rank", "rank", "entrants", 1),
                ("bb100", "bb", "hands", 100),
                ("vpip", "vpip", "hands", 100),
                ("pfr", "pfr", "hands", 100),
                ("allin", "shove", "shove_opp", 100),
                ("call_pct", "call", "price", 100),
                ("threebet", "3b", "3b_opp", 100),
                ("fallback", "fallback", "decisions", 100),
            ]:
                expected = (
                    round(scale * c[numerator] / c[denominator], 4)
                    if c[denominator]
                    else None
                )
                check(row[field] == expected, (name, field))
            check(
                c["illegal"] == c["invalid_candidates"] == c["safety_fallback"] == 0,
                name,
            )
            if label.startswith(("v1", "v2")):
                check_choices(c, c["actions"], name)
                check(
                    c["fallback"] == c["remapped"] + c["unmapped"], (name, "fallback")
                )
            check(
                0 <= row["median_ms"] <= row["p95_ms"] <= row["p99_ms"] <= row["max_ms"]
                and 0 <= row["over100"] <= row["decisions"]
                and bool(row["over100"]) == (row["max_ms"] > 100),
                name,
            )
        if group == "C_2":
            # Heads-up only: both players participate in exactly the same
            # hands, so the two per-seed BB/100 rates must cancel as well.
            check_heads_up(entries)
        n = totals["entrants"] // games[group]
        rotations = games[group] // len(seeds[group])
        check(
            all(
                isclose(r, rotations * n * (n + 1) / 2) for r in rank_per_seed.values()
            ),
            (group, "rank mass per seed"),
        )
        check(
            all(w == rotations for w in winners_per_seed.values()),
            (group, "winners per seed"),
        )
        check(totals["rank"] == games[group] * n * (n + 1) // 2, (group, "rank mass"))
        check(totals["wins"] == games[group], (group, "winners"))
        check(abs(totals["bb"]) < 1e-5, (group, "zero-sum BB"))
    print(
        result["kinds"],
        result["games"],
        "tournaments,",
        counts["hands"],
        "seat-hands,",
        counts["actions"],
        "actions",
    )


def check_heads_up(entries):
    first, second = entries["v1"], entries["v2"]
    check(first["hands"] == second["hands"], "heads-up seat hands")
    for key, row in first["seeds"].items():
        check(
            isclose(row["bb100"], -second["seeds"][key]["bb100"], abs_tol=1e-8),
            ("heads-up net", key),
        )


def check_fixtures(fixed):
    views = dict(examples())
    check(fixed["A"].keys() == FIXTURES.keys() == views.keys(), "fixed cases")
    for name, case in fixed["A"].items():
        check(case.keys() == {"v1", "v2"}, name)
        view = views[name]
        for row in case.values():
            check(sum(row["actions"].values()) == row["n"] == 512, name)
            check_choices(Counter(row["counts"]), row["n"], name)
            check(0 <= row["p50_ms"] <= row["p95_ms"], name)
            for move, count in row["actions"].items():
                check(
                    type(count) is int
                    and count > 0
                    and (move == "raise" or valid(view, (move, 0))),
                    (name, move),
                )
            for amount, count in row["targets"].items():
                # A short shove outside the raise interval is its own legal move.
                check(
                    type(count) is int
                    and count > 0
                    and (
                        valid(view, ("raise", int(amount)))
                        or (
                            int(amount) == view["legal"]["maximum"]
                            and view["legal"]["allin"]
                        )
                    ),
                    (name, amount),
                )
            actions = Counter(row["actions"])
            allin_attack = view["legal"]["maximum"] > view["top"]
            check(
                row["targets"].get(str(view["legal"]["maximum"]), 0)
                == actions["allin"] * allin_attack,
                (name, "all-in targets"),
            )
            check(
                sum(row["targets"].values())
                == actions["raise"] + actions["allin"] * allin_attack,
                (name, "aggressive sizes"),
            )
    check(
        fixed["styles"].keys() == set(STYLES)
        and fixed["levels"].keys() == set(LOCAL_MODES),
        "style and difficulty coverage",
    )
    check(
        fixed["levels"]["normal"] == fixed["styles"]["balanced"],
        "shared decision panel",
    )
    check(fixed["source_hands"] == 128, "fixed hand count")
    panel = list(panels(fixed["source_hands"]))
    expected = (
        len(panel),
        sum(v["street"] == 0 for v in panel),
        sum(v["legal"]["call"] > 0 for v in panel),
    )
    for row in [*fixed["styles"].values(), *fixed["levels"].values()]:
        check(
            (row["points"], row["pre"], row["price"]) == expected, "fixed denominators"
        )
        check_choices(Counter(row["counts"]), len(panel), "fixed panel")
        check(
            all(
                0 <= row[k] <= 100
                for k in ("VPIP", "PFR", "raise", "post", "call", "allin")
            )
            and row["PFR"] <= row["VPIP"],
            "fixed action frequencies",
        )


def check_abstraction(study, training):
    expected = Counter(
        (n, cap, 300_000, seed + cap * 101)
        for n in BUCKETS
        for cap in CAPS
        for seed in (2301, 4849)
    )
    actual = Counter(
        (row["buckets"], row["cap"], row["samples"], row["seed"])
        for row in study["details"]
    )
    check(actual == expected, "bucket panel")
    for row in study["details"]:
        check(
            0 <= row["coverage"] <= 1
            and 0 <= row["gap"] < float("inf")
            and row["seconds"] > 0,
            "bucket observation",
        )
    means = {
        str(n): round(
            mean(row["gap"] for row in study["details"] if row["buckets"] == n), 6
        )
        for n in BUCKETS
    }
    check(means == study["mean_gap"], "bucket means")
    model = bundle.load()
    check(
        int(min(means, key=means.get))
        == study["choice"]
        == training["buckets"]
        == model["buckets"],
        "abstraction",
    )
    recomputed = {
        str(cap): round(gap(model["rows"], model["buckets"], cap), 7) for cap in CAPS
    }
    check(recomputed == training["final_street_br"], "river best responses")


def check_studies(training, timing):
    model = bundle.load()
    for key in ("seed", "turn", "river", "preflop_samples", "buckets"):
        check(training[key] == model[key], key)
    check(set(training["coverage"]) == {"R", "T"}, "abstraction stages")
    for prefix, row in training["coverage"].items():
        cells = [
            r
            for name, block in model["rows"].items()
            if name.startswith(prefix + ":")
            for r in block
        ]
        check(
            row["total"] == len(cells)
            and row["observed"] == sum(r is not None for r in cells),
            ("training coverage", prefix),
        )
    sample = data("sampling")
    verify_inputs(sample["inputs"], "sampling")
    check(
        sample["views"] == {str(k): 18 for k in range(4)}
        and sample["reference"] == 4096,
        "sampling panel",
    )
    check(
        set(sample["rows"])
        == {
            f"{precision}/{n}"
            for precision, ns in [
                (0.15, [20, 32]),
                (0.62, [32, 52, 64]),
                (1.0, [32, 64, 96, 112, 160]),
            ]
            for n in ns
        },
        "sampling settings",
    )
    for row in sample["rows"].values():
        check(
            row["n"] == 288
            and 0 <= row["mae"] <= 1
            and 0 <= row["median_ms"] <= row["p95_ms"],
            "sampling",
        )
    verify_inputs(timing["inputs"], "latency")
    check(set(timing["results"]) == set(LOCAL_MODES), "latency modes")
    n = sum(1 for _ in panels(120))
    for mode, row in timing["results"].items():
        check(
            row["n"] == n
            and 0 <= row["p50_ms"] <= row["p95_ms"] <= row["p99_ms"] <= row["max_ms"],
            mode,
        )
        check_choices(Counter(row["counts"]), n, mode)


def main():
    formal, budget = data("arena"), data("budget")
    for record, spec in ((formal, ("BCD", 256, 310000)), (budget, ("E", 96, 410000))):
        check((record["kinds"], record["seeds"], record["first_seed"]) == spec, spec)
        tournaments(record)
    groups = formal["groups"]
    by_pair = {
        g: compare(groups[g]["v2"], groups[g]["v1"]) for g in ("C_2", "C_6", "C_8")
    }
    for k in OPP:
        by_pair["B_" + k] = compare(
            groups[f"B_{k}_v2"]["v2"], groups[f"B_{k}_v1"]["v1/hero"]
        )
    check(formal["paired"] == by_pair, "paired intervals")
    for k in ("C_6", "C_8"):
        check(by_pair[k]["rank"]["high"] < 0, (k, "rank improvement"))
    check(all(v["rank"]["low"] <= 0 for v in by_pair.values()), "rank regression")
    fixed = data("fixed")
    verify_inputs(fixed["inputs"], "fixed")
    check_fixtures(fixed)
    s = fixed["styles"]
    check(
        s["lag"]["VPIP"] > s["tag"]["VPIP"]
        and s["nit"]["VPIP"] < s["balanced"]["VPIP"],
        "style VPIP",
    )
    check(
        s["station"]["call"] > s["balanced"]["call"]
        and s["maniac"]["raise"] > s["tight_passive"]["raise"],
        "style actions",
    )
    ranks = [
        groups["D_levels"]["v2/" + m + "/balanced"]["mean_rank"]
        for m in ["easy", "normal", "hard"]
    ]
    check(ranks[0] > ranks[1] > ranks[2], "difficulty order")
    training, timing = data("training"), data("latency")
    check_studies(training, timing)
    check_abstraction(data("buckets"), training)
    check(
        training["bytes"] == bundle.FILE.stat().st_size
        and training["bytes"] + (bundle.FILE.parents[1] / "policy.json").stat().st_size
        <= 100_000_000,
        "size",
    )
    check(
        0
        < training["training_seconds"]
        <= training["validation_included_seconds"]
        <= 1800,
        "training budget",
    )
    check(
        all(
            r["over100"] == 0 and r["max_ms"] <= 100 for r in timing["results"].values()
        ),
        "decision budget",
    )
    check(
        resolve(DEFAULT).version == timing["version"] == "river-mccfr-v2",
        "enabled version",
    )
    check(
        (ROOT / "docs/STRATEGY.md").read_text(encoding="utf8") == generate(),
        "outdated docs/STRATEGY.md",
    )
    print("A-D, sampling budget, intervals, resource limits and policy selection OK")


if __name__ == "__main__":
    main()
