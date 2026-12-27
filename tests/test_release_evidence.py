"""Corrupt a single fact in memory. A plausible headline alone must not pass."""

import pytest

from training.provenance import measured_inputs, verify_inputs
from training.report import data
from training.verify_release import (
    check_abstraction,
    check_fixtures,
    check_heads_up,
    tournaments,
)


def test_release_rejects_stale_or_incomplete_input_set():
    previous = measured_inputs()
    verify_inputs(previous)
    del previous["backend/poker/agents/price.py"]
    with pytest.raises(ValueError, match="price.py"):
        verify_inputs(previous)
    with pytest.raises(ValueError, match="sampling.py"):
        verify_inputs(measured_inputs("fixed"), "sampling")


@pytest.mark.parametrize(
    "case",
    ["illegal", "fraction", "denominator", "wrong_rate", "seed", "winner", "time"],
)
def test_release_checks_the_underlying_measurements(case):
    report = data("budget")
    # Allow a future run to use newer sources. This test isolates arithmetic.
    report["inputs"] = measured_inputs()
    row = next(iter(report["groups"]["E_budget"].values()))
    counts = row["counts"]
    if case == "illegal":
        counts["invalid_candidates"] = 1
    if case == "fraction":
        counts["candidates"] += 0.5
    if case == "denominator":
        counts["3b_opp"] = counts["3b"] - 1
    if case == "wrong_rate":
        row["vpip"] += 1
    if case == "seed":
        # Preserve averages and deviations but break per-seed cross-seat conservation.
        seats = list(row["seeds"].values())
        a = seats[0]
        b = next(s for s in seats if s["rank"] != a["rank"])
        a["rank"], b["rank"] = b["rank"], a["rank"]
    if case == "winner":
        seats = list(row["seeds"].values())
        a = next(s for s in seats if s["wins"] > 0)
        b = next(s for s in seats if s is not a and s["wins"] < 3)
        a["wins"] -= 1
        b["wins"] += 1
    if case == "time":
        row["over100"] = 0 if row["over100"] else 1
    with pytest.raises(ValueError, match="Invalid release evidence"):
        tournaments(report)


@pytest.mark.parametrize(
    "case", ["illegal", "bad_size", "fake_shove", "failed_sampler"]
)
def test_release_checks_each_fixture_including_nonzero_bet_sizes(case):
    report = data("fixed")
    row = report["A"]["AA"]["v2"]
    if case == "illegal":
        row["actions"]["check"] = row["actions"].pop("call")
    elif case == "bad_size":
        row["targets"]["201"] = row["targets"].pop(next(iter(row["targets"])))
    elif case == "fake_shove":
        row["actions"]["allin"] = 1
        row["actions"]["raise"] -= 1
    else:
        row["counts"]["safety_fallback"] = 1
    with pytest.raises(ValueError, match="Invalid release evidence"):
        check_fixtures(report)


@pytest.mark.parametrize(
    "case", ["missing", "duplicate", "seed", "budget", "average", "gap"]
)
def test_bucket_selection_requires_all_trials_and_real_best_response(case):
    pilot, trained = data("buckets"), data("training")
    if case == "missing":
        pilot["details"].pop()
    if case == "duplicate":
        pilot["details"][0] = pilot["details"][1]
    if case == "seed":
        pilot["details"][0]["seed"] += 1
    if case == "budget":
        pilot["details"][1]["samples"] += 100
    if case == "average":
        pilot["mean_gap"]["48"] *= 2
    if case == "gap":
        trained["final_street_br"]["2"] = 0.0
    with pytest.raises(ValueError, match="Invalid release evidence"):
        check_abstraction(pilot, trained)


def test_heads_up_detects_common_bias_even_with_unchanged_paired_intervals():
    entries = data("arena")["groups"]["C_2"]
    check_heads_up(entries)
    for side in entries.values():
        for point in side["seeds"].values():
            point["bb100"] += 10
    with pytest.raises(ValueError, match="heads-up net"):
        check_heads_up(entries)
