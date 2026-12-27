"""Regression cases for short stacks, posterior sampling and evaluation inputs."""

from copy import deepcopy
from itertools import accumulate

import pytest

from backend.poker.agents.equity import revealed_equity
from backend.poker.agents.price import forecast, matched_call
from backend.poker.agents.v2.bundle import load, validate
from backend.poker.agents.v2.continuation import Continuation
from backend.poker.agents.v2.policy import distribution
from backend.poker.agents.v2.ranges import BITS, COMBOS, Observation, Range
from backend.poker.agents.v2.ranks import INDEX
from backend.poker.agents.v2.spot import Spot
from backend.poker.agents.v2.texture import board_info
from training.fixtures import table, view
from training.opponents import scripted


def three_way(button, small, big):
    stacks = (button, small, big)
    g = table(3, sum(stacks) // 3)
    g.hand = g.dealer = 0
    g.sb, g.bb = 1, 2
    for seat, stack in zip(g.seats, stacks, strict=True):
        seat.chips = stack
    g._deal()
    return g


@pytest.mark.parametrize("shove", [3000, 6000])
def test_short_pending_blind_cannot_win_the_deep_side_pot(shove):
    g = three_way(shove, shove - 400, 400)
    g.act("allin")
    s = Spot.parse(g.view(g.actor))
    pending = Continuation(s)
    # The big blind risks its last 200 for a main pot of 3 x 400. Doubling
    # the deep players' stacks cannot improve the big blind's price.
    assert matched_call((shove, shove - 400, 200), 2, 200) == (200, 1 / 6)
    assert pending.thresholds == [(1, pytest.approx(0.35 + 1.12 / 6 + 0.009))]
    assert pending.fixed[2] == [(1200, (0, 1)), (2 * (shove - 800), (0,))]


def test_no_phantom_fold_after_short_forced_blinds():
    g = three_way(100, 2880, 20)
    s = Spot.parse(g.view(g.actor))
    pending = Continuation(s)
    assert pending.thresholds == []
    assert pending.fixed == (100, 220, [(60, (0, 1)), (160, (0,))])
    g.act("allin")
    assert g.done and g.show and not g.seats[1].folded
    assert [p["amount"] for p in g.pots] == [60, 160]


def test_cannot_extract_value_from_an_unmatched_raise():
    g = three_way(500, 2000, 500)
    g.act("allin")
    v = view(g, "As Ac")
    assert v["legal"]["minimum"] == 800 and v["legal"]["allin"]
    options, _ = distribution(v, "hard", 9)
    assert options == {("call", 0): 1.0}


def test_weak_starting_hand_can_profitably_close_a_short_side_pot():
    g = three_way(400, 50, 2550)
    g.act("allin")
    v = view(g, "6s 4d")
    s = Spot.parse(v)
    assert s.closing and s.pre < 0.17
    assert forecast(v, s.actor, s.live) == (200, [(150, [0, 1, 2]), (700, [0, 2])])
    options, equity = distribution(v, "hard", 170, trials=1024)
    assert equity.price == pytest.approx(200 / 850)
    assert equity.share > equity.price + 0.05
    assert options == {("call", 0): 1.0}


@pytest.mark.parametrize("stack", [400, 401])
def test_random_opponent_has_only_one_way_to_shove(stack):
    g = table(2, stack)
    v = g.view(g.actor)
    options = {scripted("random", v, seed) for seed in range(100)}
    expected = {("fold", 0), ("call", 0), ("allin", 0)}
    if stack == 401:
        expected.add(("raise", 400))
    assert options == expected


def test_fixed_pressure_stops_after_the_third_bet_even_when_short():
    g = table(2, 700)
    g.act("raise", 400)
    g.act("raise", 600)
    v = g.view(g.actor)
    assert v["nbet"] == 3 and v["legal"]["allin"] and not v["legal"]["minimum"]
    assert scripted("pressure", v, 3) == ("call", 0)


def test_range_retry_limit_keeps_both_prior_and_action_likelihood():
    # Deliberately force the rejection sampler onto its bounded fallback.
    class BlockedDraws:
        def random(self):
            return 0.0

        def choices(self, population, weights):
            self.masses = {c[:2]: w for c, w in zip(population, weights, strict=True)}
            return [population[0]]

    rng = BlockedDraws()
    prior = {(1, 2): 1, (1, 3): 4, (2, 3): 8}
    cdf = tuple(accumulate(prior.get((a, b), 1) for a, b, *_ in COMBOS))
    board = tuple(INDEX[c] for c in ("3h", "4c", "Ks"))
    observation = Observation(board_info(board), 0.7)
    holdings = Range(cdf, (observation,), 1.0)
    blocked = sum(BITS) ^ (BITS[1] | BITS[2] | BITS[3])
    assert holdings.draw(rng, blocked) == (1, 2, BITS[1] | BITS[2])
    assert rng.masses == pytest.approx(
        {
            pair: weight * observation.weight(*pair) ** 0.73
            for pair, weight in prior.items()
        }
    )


@pytest.mark.parametrize("bad", ["seed", "samples", "root", "child"])
def test_bundle_rejects_inconsistent_training_evidence(bad):
    data = deepcopy(load())
    if bad == "seed":
        del data["seed"]
    elif bad == "samples":
        data["preflop_samples"] = True
    elif bad == "root":
        data["rows"]["R:2:"][0][0] += 1
    else:
        row = next(r for r in data["rows"]["T:5:c"] if r)
        row[0] = data["turn"]
    with pytest.raises(ValueError, match="训练"):
        validate(data)


def test_all_in_equity_rejects_live_omniscient_views_and_ignores_refunds():
    v = {
        "board": ["3h", "8c", "Ks"],
        "seats": [
            {"playing": True, "folded": False, "paid": p, "hole": cards.split()}
            for p, cards in [(100, "As Kh"), (300, "8h 7h"), (1200, "Qs Js")]
        ],
    }
    with pytest.raises(ValueError, match="公开摊牌"):
        revealed_equity({**v, "actor": 0})
    with pytest.raises(ValueError, match="公开摊牌"):
        revealed_equity({**v, "show": False})
    equity = revealed_equity(v)
    v["seats"][2]["paid"] = 300
    v["board"].reverse()
    for seat in v["seats"]:
        seat["hole"].reverse()
    assert revealed_equity(v) == equity
    v["seats"].reverse()
    rotated = revealed_equity(v)
    assert rotated["shares"] == {
        str(2 - int(i)): share for i, share in equity["shares"].items()
    }
