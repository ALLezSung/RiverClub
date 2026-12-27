"""Map decision history to a trained information set, with explicit fallback counts."""

from functools import lru_cache
from math import log

from .bundle import load
from .game import CAPS, Node
from .spot import fraction


@lru_cache(maxsize=8192)
def _path(model, cap, lead, targets):
    node = Node(model, cap)
    if lead:
        node = node.edges()["c"]
    for i, f in enumerate(targets):
        sizes = node.stakes()
        if i + 1 < len(targets):
            sizes.pop("a", None)
        if not sizes:
            return None
        chosen = min(
            sizes,
            key=lambda key: abs((sizes[key] - node.theirs) / (2 * node.theirs) - f),
        )
        node = node.edges()[chosen]
    return node


def lookup(spot, quality, stats):
    data = load()
    n = data["buckets"]
    rank = max(0, min(n - 1, int(quality * n)))
    facing = bool(spot.price)
    depth = max(1, spot.v["nbet"]) if facing else 0
    lead = bool(spot.current and spot.current[0].move == "Check")
    model = "T" if spot.street in (1, 2) and depth <= 2 else "R"
    # The post and all other voluntary full bets use the real cap convention.
    sizes = [0.33] if not spot.street else []
    sizes.extend(
        round(min(2.0, fraction(d)) * 6) / 6
        for d in spot.attacks
        if d.full or not d.top
    )
    targets = tuple((sizes + [0.67] * depth)[:depth])
    preferred = 1 + 2 * spot.starting_spr
    caps = sorted(CAPS, key=lambda c: abs(log(c / preferred)))
    stats["decisions"] += 1
    for cap in caps:
        node = _path(model, cap, lead, targets)
        if node is None or node.facing != facing:
            continue
        values = data["rows"][node.key()]
        for ix in (rank, rank - 1, rank + 1):
            if ix < 0 or ix >= n or not values[ix]:
                continue
            hits, *row = values[ix]
            stats["exact" if cap == caps[0] and ix == rank else "remapped"] += 1
            stats["pair_model" if model == "T" else "terminal_model"] += 1
            return dict(zip(node.edges(), row, strict=True)), min(1.0, hits / 150)
    stats["unmapped"] += 1
    return {}, 0.0
