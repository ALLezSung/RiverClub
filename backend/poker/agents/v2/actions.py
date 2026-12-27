"""Project abstract action mass onto legal engine commands once."""

from collections import defaultdict
from math import isfinite


def valid(v, choice):
    a, to = choice
    legal = v["legal"]
    if a == "raise":
        return bool(
            type(to) is int
            and legal["minimum"]
            and legal["minimum"] <= to <= legal["maximum"]
        )
    if to != 0:
        return False
    if a in ("check", "fold", "allin"):
        return legal[a]
    return a == "call" and legal["call"] > 0


def project(spot, fold, attack, sizes, stats):
    """Fractional wagers refer to the pot *after* calling. Duplicate targets
    are combined before sampling, including short shoves and all-in calls.
    """
    v = spot.v
    legal = v["legal"]
    amounts = defaultdict(float)
    stack = v["seats"][v["actor"]]["chips"]

    def push(choice, mass):
        if mass <= 0:
            return
        stats["candidates"] += 1
        if not isfinite(mass) or not valid(v, choice):
            stats["invalid_candidates"] += 1
            return
        if choice in amounts:
            stats["merged"] += 1
        amounts[choice] += mass

    if fold > 0:
        if legal["fold"]:
            push(("fold", 0), fold)
        else:
            stats["blocked"] += 1
            fold = 0.0
    # Even when the rules permit a raise, opponents who can only call short
    # cannot contest a single extra chip. Merge that weight into the call.
    if attack and not (spot.can_attack and spot.covered_raise):
        stats["blocked"] += 1
        attack = 0.0
    passive = (
        "check" if legal["check"] else "allin" if legal["call"] == stack else "call"
    )
    push((passive, 0), 1.0 - fold - attack)
    scale = sum(w for _, w in sizes if w > 0)
    if attack > 0 and scale > 0:
        for ratio, w in sizes:
            if w <= 0:
                continue
            target = (
                legal["maximum"]
                if ratio is None
                else v["top"] + round((v["pot"] + legal["call"]) * ratio)
            )
            if legal["minimum"] is None:
                if target != legal["maximum"]:
                    stats["clipped"] += 1
                target = legal["maximum"]
            else:
                exact = min(legal["maximum"], max(legal["minimum"], target))
                if target != exact:
                    stats["clipped"] += 1
                target = exact
            candidate = (
                ("allin", 0) if target == legal["maximum"] else ("raise", target)
            )
            push(candidate, w / scale * attack)
    z = sum(amounts.values())
    if not z:
        stats["safety_fallback"] += 1
        return {("check" if legal["check"] else "fold", 0): 1.0}
    return {choice: p / z for choice, p in amounts.items() if p / z > 0}
