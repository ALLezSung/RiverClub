"""Map a public decision view to the closest trained single-street subgame."""

import json
from collections import Counter
from pathlib import Path
from random import Random

from ..engine import DECK
from ..engine.settings import BET_CAP
from ..engine.settlement import pot_layers
from .abstraction import BUCKETS, node, validate_policy

POLICY = validate_policy(
    json.loads(Path(__file__).with_name("policy.json").read_text())
)
RANK = {r: i for i, r in enumerate("23456789TJQKA", 2)}


def straight(values):
    if 14 in values:
        values.add(1)
    run = 0
    for x in range(14, 0, -1):
        run = run + 1 if x in values else 0
        if run == 5:
            return x + 4
    return 0


def score(cards):
    """Fast 7-card rank for rollouts only. Actual payouts use PokerKit."""
    suits = Counter(c[1] for c in cards)
    flush = next((s for s, n in suits.items() if n >= 5), None)
    if flush:
        ranks = {RANK[c[0]] for c in cards if c[1] == flush}
        high = straight(ranks)
        if high:
            return 8, high
        return 5, sorted(ranks, reverse=True)[:5]
    counts = Counter(RANK[c[0]] for c in cards)
    values = sorted(counts, key=lambda x: (counts[x], x), reverse=True)
    a, b = values[:2]
    if counts[a] == 4:
        return 7, a, max(values[1:])
    if counts[a] == 3 and counts[b] >= 2:
        return 6, a, b
    high = straight(set(values))
    if high:
        return 4, high
    if counts[a] == 3:
        return 3, values[:3]
    if counts[b] == 2:
        return 2, a, b, max(values[2:])
    return (1 if counts[a] == 2 else 0), values[: (4 if counts[a] == 2 else 5)]


def closing_pots(v):
    """Weight each contested pot separately when a call ends the betting."""
    seats = v["seats"]
    hero = v["actor"]
    call = v["legal"]["call"]
    if not call or not v["board"]:
        return ()
    limit = seats[hero]["paid"] + call
    rivals = [
        i for i, s in enumerate(seats) if i != hero and s["playing"] and not s["folded"]
    ]
    if len(rivals) < 2 or any(
        seats[i]["chips"] and seats[i]["paid"] < limit for i in rivals
    ):
        return ()
    paid = [min(limit, s["paid"]) for s in seats]
    paid[hero] = limit
    layers = pot_layers(paid, [hero, *rivals])
    if len(layers) == 1:
        return ()
    return [
        (amount / sum(paid), [rivals.index(i) for i in eligible if i != hero])
        for amount, eligible in layers
    ]


def layer_share(us, others, layers):
    share = 0.0
    for weight, eligible in layers:
        ranks = [others[i] for i in eligible]
        if all(us >= rank for rank in ranks):
            share += weight / (1 + ranks.count(us))
    return share


def strength(hole, board, rng, trials, opponents=1, layers=()):
    """Return pairwise strength for the HU table and multiway share for pricing.
    Preflop uses a heuristic, with no claim of exact equity.
    """
    if not board:
        hi, lo = sorted((RANK[c[0]] for c in hole), reverse=True)
        q = (
            min(0.99, 0.54 + 0.038 * hi)
            if hi == lo
            else min(
                0.97,
                max(
                    0.02,
                    (hi * 2 + lo - 12) / 31
                    + 0.09 * (hole[0][1] == hole[1][1])
                    - 0.023 * max(0, hi - lo - 2),
                ),
            )
        )
        return q, None
    pool = [c for c in DECK if c not in board + hole]
    pair = share = 0.0
    for _ in range(trials):
        draw = rng.sample(pool, 2 * opponents + 5 - len(board))
        run = board + draw[2 * opponents :]
        us = score(run + hole)
        ranks = [] if layers else None
        ties = 0
        lost = False
        for pos in range(0, opponents * 2, 2):
            them = score(run + draw[pos : pos + 2])
            if layers:
                ranks.append(them)
            pair += (us > them) + 0.5 * (us == them)
            ties += us == them
            lost |= us < them
        if layers:
            share += layer_share(us, ranks, layers)
        elif not lost:
            share += 1 / (1 + ties)
    return pair / (trials * opponents), share / trials


def call_price(v):
    # Hero cannot win amounts beyond their total contribution even if the
    # displayed pot includes a larger bet or other players' side pots.
    call = v["legal"]["call"]
    if not call:
        return 0.0
    limit = v["seats"][v["actor"]]["paid"] + call
    return call / (call + sum(min(s["paid"], limit) for s in v["seats"]))


def lookup(v, quality, stats=None):
    legal = v["legal"]
    # Depth for the chart is distinct from the tournament cap counter.
    depth = max(1, min(BET_CAP, v["nbet"])) if legal["call"] else 0
    start_pot = v["pot"] - sum(s["bet"] for s in v["seats"])
    effective = min(
        legal["maximum"],
        max(
            s["chips"] + s["bet"]
            for i, s in enumerate(v["seats"])
            if i != v["actor"] and s["playing"] and not s["folded"]
        ),
    )
    spr = effective / max(v["big"], start_pot)
    cap = 4 if spr < 2 else 16 if spr < 10 else 100
    street = [e for e in v["events"] if e[0] == v["street"]]
    history = "c" if street and street[0][2] == "Check" else ""
    if depth:
        opening = next((e[3] for e in street if e[2] in ("Bet", "All in")), 0)
        history += ("p" if start_pot and opening >= 0.8 * start_pot else "r") + "r" * (
            depth - 1
        )
    rank = max(0, min(BUCKETS - 1, int(quality * BUCKETS)))
    if stats is not None:
        stats["decisions"] += 1
    for h in dict.fromkeys([history, "r" * depth]):
        for c in dict.fromkeys([cap, 16, 100, 4]):
            row = POLICY.get(f"{c}:{h}:{rank}")
            if row is None:
                continue
            n = node(c, h)
            if n.facing != bool(legal["call"]):
                continue
            if stats is not None:
                stats["exact" if (h, c) == (history, cap) else "remapped"] += 1
            return dict(zip(n.actions, row, strict=True))
    if stats is not None:
        stats["unmapped"] += 1
    return None


def choose(v, mode, seed, trials=64, stats=None):
    rng = Random(seed)
    me = v["seats"][v["actor"]]
    legal = v["legal"]
    others = sum(s["playing"] and not s["folded"] for s in v["seats"]) - 1
    strength_hu, equity = strength(
        me["hole"], v["board"], rng, trials, others, closing_pots(v)
    )
    quality = max(
        0,
        min(
            0.999,
            strength_hu
            - 0.025 * (others - 1)
            + (0.035 if v["actor"] == v["dealer"] else 0),
        ),
    )
    odds = call_price(v)
    row = lookup(v, quality, stats)
    can_raise = (
        legal["minimum"] is not None or legal["allin"] and legal["maximum"] > v["top"]
    )
    actions = "crp" if legal["check"] else "fcr"
    if row is None:
        # Price the call even if a deep history was never reached in training.
        estimate = equity if equity is not None else quality
        row = {"c": 1.0} if estimate >= odds else {"f": 1.0}
    if not legal["check"]:
        if odds < 0.12 and quality > 0.25:
            moved = row.get("f", 0) * 0.85
            row["c"] = row.get("c", 0) + moved
            row["f"] = row.get("f", 0) - moved
        if v["nbet"] >= 3 and quality < 0.65 and odds > 0.22:
            row["f"] = row.get("f", 0) + 1
        if quality > 0.88:
            row["c"] = row.get("c", 0) + row.get("f", 0)
            row["f"] = 0
        # Against a closing all-in, there are no future betting decisions.
        if (
            equity is not None
            and not can_raise
            and (
                legal["call"] == me["chips"]
                or all(
                    not s["chips"] or s["folded"] or i == v["actor"]
                    for i, s in enumerate(v["seats"])
                )
            )
        ):
            row = {"c": 1.0} if equity >= odds else {"f": 1.0}
    error = {"easy": 0.61, "normal": 0.23, "hard": 0}[mode]
    if rng.random() < error:
        row = dict(
            zip(actions, [0.75, 0.16, 0.09] if legal["check"] else [0.08, 0.79, 0.13])
        )
    if not can_raise:
        row["c"] = row.get("c", 0) + row.pop("r", 0) + row.pop("p", 0)
    act = rng.choices(list(row), list(row.values()))[0]
    if act == "f":
        return "fold", 0
    if act in "rp":
        if not legal["minimum"]:
            return "allin", 0
        target = v["top"] + round(
            (v["pot"] + legal["call"]) * (1 if act == "p" else 0.6)
        )
        return "raise", min(legal["maximum"], max(legal["minimum"], target))
    return ("check" if legal["check"] else "call"), 0
