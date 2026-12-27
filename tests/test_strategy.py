from collections import Counter
from random import Random

import pytest

from backend.poker.agents.abstraction import SCHEMA, node, validate_policy
from backend.poker.agents.local import (
    POLICY,
    call_price,
    closing_pots,
    layer_share,
    lookup,
    score,
    strength,
)
from backend.poker.engine import Game
from training.train import train
from training.verify import exploitability


def test_four_of_a_kind_uses_highest_kicker_even_over_pair():
    assert score("2h 2d 2c 2s 3s 3c Ah".split()) == (7, 2, 14)


def test_multiway_board_ties():
    q, share = strength(["2d", "3s"], "Th Jh Qh Kh Ah".split(), Random(1), 64, 2)
    assert q == 0.5 and share == pytest.approx(1 / 3)


def test_lose_main_win_side_and_split_side():
    # A short opponent can win 30 while the hero and deep rival contest 180.
    v = dict(
        actor=0,
        board=["2s", "3d", "4h"],
        legal=dict(call=80),
        seats=[
            dict(playing=True, folded=False, paid=p, chips=c)
            for p, c in [(20, 80), (10, 0), (100, 500)]
        ],
    )
    layers = closing_pots(v)
    assert layer_share(2, [3, 1], layers) == pytest.approx(180 / 210)
    assert layer_share(2, [3, 2], layers) == pytest.approx(90 / 210)
    assert layer_share(2, [2, 2], layers) == pytest.approx(100 / 210)


def test_sidepot_price_excludes_ineligible_chips():
    v = dict(
        actor=0, seats=[dict(paid=p) for p in (20, 1000, 1000, 50)], legal=dict(call=80)
    )
    assert call_price(v) == 80 / 350


def test_facing_short_bet_never_uses_check_weights():
    g = Game(dict(stack=20000, small=100, bots=["hard"] * 3, interval=20), 0)
    v = g.view(g.actor)
    v["nbet"] = 0
    stats = Counter()
    row = lookup(v, 0.5, stats)
    assert "f" in row and "p" not in row
    assert (
        stats["decisions"]
        == stats["exact"] + stats["remapped"] + stats["unmapped"]
        == 1
    )
    assert node(100, "").actions == "crp" and node(100, "r").actions == "fcr"
    assert node(100, "rrrrr").actions == "fc"


@pytest.mark.parametrize(
    "row", [[0.5, 0.5], [1, 1, -1], [0.1, 0.1, 0.1], [0, 0, float("nan")]]
)
def test_corrupt_policy_never_loaded(row):
    with pytest.raises(ValueError):
        validate_policy({"schema": SCHEMA, "policy": {"16::1": row}})


def test_trained_policy_best_response_and_reproducibility():
    assert train(1500) == train(1500)
    baseline = exploitability({})
    for cap, gap in exploitability(POLICY).items():
        assert 0 <= gap < 0.03 < baseline[cap]
