"""Check pricing against showdown branches and the table against a pure best response."""

from collections import Counter
from copy import deepcopy
from itertools import product
from math import isclose
from random import Random

from backend.poker.agents.price import forecast, matched_price
from backend.poker.agents.v2.actions import valid
from backend.poker.agents.v2.bundle import load
from backend.poker.agents.v2.game import Node, public_nodes
from backend.poker.agents.v2.policy import distribution
from backend.poker.agents.v2.profiles import LEVELS, STYLES
from backend.poker.agents.v2.spot import Spot
from backend.poker.engine import Game
from backend.poker.engine.settlement import pot_layers
from training.preflop import estimate
from training.solve import gap

STACKS = (
    1,
    29,
    50,
    99,
    100,
    101,
    150,
    199,
    200,
    201,
    250,
    300,
    399,
    400,
    401,
    600,
    950,
    1500,
    1999,
    2200,
)


def hand(n, index, rng):
    settings = {
        "stack": 2000,
        "small": 100,
        "interval": 20,
        "bots": ["normal"] * (n - 1),
    }
    game = Game(settings, 5600 + index)
    stacks = rng.choices(STACKS, k=n - 1)
    stacks.append(n * 2000 - sum(stacks))
    assert min(stacks) > 0
    rng.shuffle(stacks)
    for player, stack in zip(game.seats, stacks, strict=True):
        player.chips = stack
    game.hand = 0
    game._deal()
    return game


def next_move(game, rng):
    legal = game.legal()
    moves = [("check", 0) if legal["check"] else ("call", 0)] * 5
    if legal["fold"]:
        moves += [("fold", 0)] * 2
    if legal["minimum"]:
        moves += [
            ("raise", legal["minimum"]),
            ("raise", rng.randint(legal["minimum"], legal["maximum"])),
        ]
    if legal["allin"]:
        moves += [("allin", 0)]
    return rng.choice(moves)


def crosscheck(game, view, fold_behind, counts):
    """Force a showdown with no further raises using the production rules."""
    actor = game.actor
    sim = deepcopy(game)
    sim.act("check" if game.legal()["check"] else "call")
    while not sim.done:
        sim.act("check" if sim.legal()["check"] else "fold" if fold_behind else "call")
    live = [i for i, s in enumerate(sim.seats) if s.hole and not s.folded]
    paid = [s.paid for s in sim.seats]
    actual = pot_layers(paid, live)
    assert [a for a, _ in actual] == [p["amount"] for p in sim.pots]
    eligible = [(a, ids) for a, ids in actual if actor in ids]
    risk = max(0, paid[actor] - view["seats"][actor]["paid"])
    predicted = forecast(view, actor, live)
    assert predicted == (risk, eligible), (view, sim.events, predicted, risk, eligible)
    if fold_behind:
        immediate = risk / sum(a for a, _ in eligible)
        assert isclose(matched_price(view), immediate, abs_tol=1e-10), (
            view,
            sim.events,
        )
    counts["continuations"] += 1
    counts["multiple_pots"] += int(len(eligible) > 1)


def audit(hands=96, seed=200227):
    rng = Random(seed)
    counts = Counter()
    for n in range(2, 9):
        for k in range(hands):
            game = hand(n, k, rng)
            counts["hands"] += 1
            while not game.done:
                actor = game.actor
                view = game.view(actor)
                legal = game.legal()
                spot = Spot.parse(view)
                mode = rng.choice(tuple(LEVELS))
                style = rng.choice(tuple(STYLES))
                options, equity = distribution(
                    {**view, "style": style}, mode, k + n, trials=8, review=True
                )
                assert 0 <= equity.price <= 0.500001
                assert -1e-9 <= equity.share <= 1 + 1e-9
                assert isclose(sum(options.values()), 1, abs_tol=1e-8)
                assert all(valid(view, option) for option in options)
                if not spot.covered_raise:
                    assert not any(
                        op == "raise" or op == "allin" and legal["maximum"] > game.top
                        for op, _ in options
                    )
                counts["actions"] += 1
                counts[f"street{game.street}"] += 1
                counts["short_call"] += int(legal["call"] == game.seats[actor].chips)
                for fold_behind in (False, True):
                    crosscheck(game, view, fold_behind, counts)
                game.act(*next_move(game, rng))
    return dict(seed=seed, **counts)


def bruteforce(data):
    """Compare all pure policies at the smallest cap without observing rivals."""
    n = data["buckets"]
    nodes = public_nodes("R", 2)
    model = data["rows"]
    root = nodes["R:2:"]
    strengths = range(n)
    policies = {}
    for key, node in nodes.items():
        matrix = []
        for row in model[key]:
            weights = row[1:] if row else [1.0] * len(node.edges())
            matrix.append(
                dict(
                    zip(node.edges(), [w / sum(weights) for w in weights], strict=True)
                )
            )
        policies[node.path] = matrix

    def payoff(node, rival):
        acting = len(node.path) % 2
        moves = {plan[node.path]: 1} if acting == hero else policies[node.path][rival]
        value = 0.0
        for code, p in moves.items():
            child = node.edges()[code]
            if isinstance(child, Node):
                result = payoff(child, rival)
            elif code == "f":
                result = node.mine * (-1 if acting == hero else 1)
            else:
                result = node.theirs * ((ours > rival) - (ours < rival))
            value += p * result
        return value

    total = 0.0
    for hero in (0, 1):
        own = {
            node.path: node.edges()
            for node in nodes.values()
            if len(node.path) % 2 == hero
        }
        plans = [dict(zip(own, moves, strict=True)) for moves in product(*own.values())]
        assert len(plans) == 36
        for ours in strengths:
            outcomes = []
            for plan in plans:
                outcomes.append(sum(payoff(root, other) for other in strengths) / n)
            total += max(outcomes)
    expected = total / (2 * n)
    actual = gap(model, n, 2)
    assert isclose(expected, actual, abs_tol=1e-12), (expected, actual)
    return dict(pure=expected, tree=actual)


def check_tables():
    data = load()
    best_response = bruteforce(data)
    codes = sorted(data["preflop"])
    for code in codes:
        _, row = estimate((code, data["preflop_samples"], data["seed"]))
        assert row == data["preflop"][code], (code, row, data["preflop"][code])

    gaps = {
        str(cap): round(gap(data["rows"], data["buckets"], cap), 7)
        for cap in data["caps"]
    }
    return dict(
        best_response=best_response, preflop_cells=len(codes) * 7, river_gap=gaps
    )
