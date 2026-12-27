"""The candidate cannot replace v1 on the basis of tournament results alone."""

from collections import Counter
from copy import deepcopy
from random import Random

import pytest
from pokerkit import StandardHighHand

from backend.poker.agents.price import contested
from backend.poker.agents.v2.actions import project, valid
from backend.poker.agents.v2.bundle import load, validate
from backend.poker.agents.v2.game import CAPS, Node
from backend.poker.agents.v2.policy import choose, distribution
from backend.poker.agents.v2.profiles import LEVELS, STYLES
from backend.poker.agents.v2.ranges import BITS, infer
from backend.poker.agents.v2.ranks import ALL, CARDS, INDEX, score
from backend.poker.agents.v2.spot import Spot
from backend.poker.agents.v2.texture import board_info, features
from backend.poker.engine.settings import STYLES as supported
from training.fixtures import examples, panels
from training.solve import gap, solve


def test_hand_rank_orders_against_pokerkit():
    rng = Random(721)
    cases = [
        "Ah 2h 3h 4h 5h 9s 9h",
        "Kh Qh Jh Th 9h Ah Ks",
        "6h 6s 6d 6c As 4s 4c",
        "2h 2d 2c 5d 5c 5s 9h",
        "2h 2s 3h 3c 4d 4h As",
        "Ah 2h 3s 4h 5h Ts Jd",
    ]
    hands = [list(map(INDEX.get, text.split())) for text in cases] + [
        rng.sample(ALL, 7) for _ in range(550)
    ]
    results = []
    for h in hands:
        cards = "".join(CARDS[i] for i in h)
        reference = StandardHighHand.from_game(cards)
        results.append((score(h), reference))
    results.sort(key=lambda x: x[0])
    for (a, x), (b, y) in zip(results, results[1:]):
        assert (a == b) == (x == y) and x <= y


def test_schema_graph_and_abstract_convergence():
    assert tuple(STYLES) == supported
    data = load()
    assert len(data["preflop"]) == 169
    assert data["preflop"]["AA"][0] > 0.82 and data["preflop"]["72o"][0] < 0.39
    for cap in CAPS:
        assert 0 <= gap(data["rows"], data["buckets"], cap) < 0.04
    for model in "RT":
        params = (model, 5, 24, 1200, 714)
        assert solve(params) == solve(params)
    assert Node("T", 12).edges()["c"].edges()["c"].future
    assert Node("R", 12).edges()["c"].edges()["c"] == "show"


@pytest.mark.parametrize(
    "bad", ["schema", "rules", "hand", "row", "nan", "count", "action"]
)
def test_refuse_bad_bundle(bad):
    data = deepcopy(load())
    row = data["rows"]["R:2:"][0]
    if bad == "schema":
        data["schema"] = "v1"
    if bad == "rules":
        data["bet_cap"] = 9
    if bad == "hand":
        del data["preflop"]["AA"]
    if bad == "row":
        row.pop()
    if bad == "nan":
        row[-1] = float("nan")
    if bad == "count":
        row[0] = 0
    if bad == "action":
        data["fractions"]["p"] = 2
    with pytest.raises(ValueError):
        validate(data)


def test_no_hidden_data_in_policy_or_pricing():
    for name, v in examples():
        other = deepcopy(v)
        other.update(
            model="paid model",
            deck=["Ah", "Kd"],
            future=["Ac", "Tc"],
            result=12,
            profile={"VPIP": 1},
        )
        for i, s in enumerate(other["seats"]):
            if i == v["actor"]:
                continue
            s.update(hole=["As", "2s"], mode="hard", style="nit")
        assert distribution(v, "hard", 414) == distribution(other, "hard", 414)
        assert choose(v, "normal", 7) == choose({**v, "style": "balanced"}, "normal", 7)


def test_fixture_probabilities_and_caps():
    cases = dict(examples())
    for key, v in cases.items():
        for mode in LEVELS:
            stats = Counter()
            options, _ = distribution(v, mode, 73, stats=stats)
            assert sum(options.values()) == pytest.approx(1)
            assert all(p > 0 and valid(v, move) for move, p in options.items())
            assert not stats["safety_fallback"] and not stats["invalid_candidates"]
            assert stats["exact"] + stats["remapped"] + stats["unmapped"] == 1
            if key in ("AA", "river_nuts"):
                assert ("fold", 0) not in options
            if key in ("fivebet", "board_tie"):
                assert options == {("call", 0): 1}
            if key == "not_reopened":
                assert not v["legal"]["allin"] and v["legal"]["maximum"] > v["top"]
                assert all(m[0] in ("call", "fold") for m in options)
            if key == "cumulative":
                assert v["nbet"] == 1 and v["legal"]["minimum"] == 600
                assert any(m[0] in ("allin", "raise") for m in options)
            if key in ("72o_early_multi_raise", "river_costly_air"):
                assert options == {("fold", 0): 1}
    s = Spot.parse(cases["side_short_call"])
    assert s.price == pytest.approx(1400 / 5900)
    layers = contested(s.v, s.actor, s.live)
    assert [n for n, _ in layers] == [1500, 4400]
    assert len(layers[-1][1]) == 2


def test_all_tiers_and_styles_are_canonical():
    stats = Counter()
    for j, view in enumerate(panels(10)):
        for style in STYLES:
            mode = list(LEVELS)[j % 3]
            options, _ = distribution(
                {**view, "style": style}, mode, j, stats=stats, trials=10
            )
            assert sum(options.values()) == pytest.approx(1)
            assert all(valid(view, c) for c in options)
            assert ("raise", view["legal"]["maximum"]) not in options
            assert not (
                ("call", 0) in options
                and view["legal"]["call"] == view["seats"][view["actor"]]["chips"]
            )
    assert stats["invalid_candidates"] == stats["safety_fallback"] == 0
    assert stats["merged"] > 0 and stats["clipped"] > 0 and stats["pair_model"] > 0


def test_tiny_stack_merges_targets_and_preserves_fold():
    s = Spot.parse(dict(examples())["short_QQ"])
    stats = Counter()
    options = project(s, 0.1, 0.7, [(5, 1), (4, 1), (None, 1)], stats)
    assert options == pytest.approx(
        {("fold", 0): 0.1, ("allin", 0): 0.7, ("call", 0): 0.2}
    )
    assert stats["merged"] == 2 and stats["clipped"] == 2


def test_blockers_no_collisions_and_draw_texture():
    s = Spot.parse(dict(examples())["side_short_call"])
    rng = Random(17)
    priors = [infer(s, i, 1.0) for i in s.rivals]
    for _ in range(150):
        excluded = sum(BITS[i] for i in s.board + s.hole)
        for rival in priors:
            a, b, mask = rival.draw(rng, excluded)
            assert a != b and not mask & excluded
            excluded |= mask
    dry = board_info(tuple(map(INDEX.get, ["Ks", "7h", "2d"])))
    wet = board_info(tuple(map(INDEX.get, ["9s", "Ts", "Jh"])))
    assert wet.wet > dry.wet
    assert features(wet, INDEX["As"], INDEX["8s"]).draw > 0.20
