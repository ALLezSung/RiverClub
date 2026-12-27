"""Showdown equity computed exclusively from the public projection."""

from itertools import combinations
from random import Random

from ..engine import DECK
from ..engine.settlement import pot_layers
from .local import score


def revealed_equity(view, trials=384):
    if view.get("actor") is not None or view.get("show") is False:
        raise ValueError("尚未进入公开摊牌")
    if type(trials) is not int or trials < 1:
        raise ValueError("权益抽样次数必须为正整数")
    seats = view["seats"]
    live = [i for i, s in enumerate(seats) if s["playing"] and not s["folded"]]
    if len(live) < 2 or not all(len(seats[i]["hole"]) == 2 for i in live):
        raise ValueError("仍有未公开的底牌")
    # Even the local player's mucked cards are ignored in this neutral display.
    board = view["board"]
    hands = [seats[i]["hole"] for i in live]
    known = set(board).union(*hands)
    if (
        len(board) not in (0, 3, 4, 5)
        or len(known) != len(board) + 2 * len(live)
        or not known.issubset(DECK)
    ):
        raise ValueError("公开牌面无效")
    pool = [c for c in DECK if c not in known]
    missing = 5 - len(board)
    # Identical visible cards get the same runouts after seat or card reordering.
    rng = Random("show/" + "/".join(sorted(known)))
    draws = (
        combinations(pool, missing)
        if missing <= 1
        else (rng.sample(pool, missing) for _ in range(trials))
    )
    paid = [s["paid"] for s in seats]
    cap = sorted(paid)[-2]
    if cap <= 0:
        raise ValueError("没有可争夺的底池")
    layers = pot_layers([min(p, cap) for p in paid], live)
    shares = dict.fromkeys(live, 0.0)
    total = 0
    for run in draws:
        final = board + list(run)
        scores = {i: score(final + seats[i]["hole"]) for i in live}
        for amount, indices in layers:
            top = max(scores[i] for i in indices)
            winners = [i for i in indices if scores[i] == top]
            for i in winners:
                shares[i] += amount / len(winners)
            total += amount
    return dict(
        shares={str(i): v / total for i, v in shares.items()},
        main=False,
        exact=missing <= 1,
    )
