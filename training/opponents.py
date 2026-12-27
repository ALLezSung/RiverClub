"""Frozen baselines. None are used to train the candidate tables."""

from random import Random

from backend.poker.agents.local import choose as legacy
from backend.poker.agents.v2.bundle import load
from backend.poker.agents.v2.policy import choose as candidate
from backend.poker.engine import Game

FIXED = ("random", "passive", "nit", "pressure", "v1")


def scripted(label, v, seed):
    legal = v["legal"]
    minimum = legal["minimum"]
    maximum = legal["maximum"]
    hero = v["seats"][v["actor"]]
    call = ("check" if legal["check"] else "call", 0)
    fold = ("check" if legal["check"] else "fold", 0)
    if label == "passive":
        return call
    if label == "random":
        rng = Random(seed)
        options = [call]
        if legal["fold"]:
            options.append(("fold", 0))
        # The maximum is already represented by all-in, even if the only
        # legal full raise exhausts the stack.
        if minimum and minimum < maximum:
            options.append(("raise", rng.randrange(minimum, maximum)))
        if legal["allin"] and maximum > v["top"]:
            options.append(("allin", 0))
        return rng.choice(options)
    if label == "nit":
        a, b = hero["hole"]
        if not v["street"]:
            good = (a[0] == b[0] and a[0] in "89TJQKA") or (
                a[0] in "AKQ" and b[0] in "AKQ"
            )
        else:
            good = a[0] == b[0] or any(c[0] in (a[0], b[0]) for c in v["board"])
        if not good:
            return fold
        if not minimum or v["nbet"] >= 2:
            return call
    if label not in ("nit", "pressure"):
        raise ValueError(label)
    if minimum and v["nbet"] < 3:
        return "raise", max(
            minimum, min(maximum, v["top"] + round((v["pot"] + legal["call"]) * 0.72))
        )
    if v["nbet"] < 3 and not minimum and legal["allin"] and maximum > v["top"]:
        return "allin", 0
    return call


def decide(model, v, seed, counter):
    version, *options = model.split("/")
    if version == "v1":
        return legacy(v, "hard", seed, stats=counter)
    if version == "v2":
        mode, style, *custom = options or ["hard", "balanced"]
        return candidate(
            {**v, "style": style},
            mode,
            seed,
            trials=int(custom[0]) if custom else None,
            stats=counter,
        )
    return scripted(model, v, seed)


def warm():
    from collections import Counter

    load()
    g = Game(dict(stack=20_000, small=100, bots=["hard"] * 5, interval=20), 800)
    for _ in range(8):
        for model in ("v1", "v2"):
            decide(model, g.view(g.actor), 1, Counter())
        g.act("check" if g.legal()["check"] else "call")
