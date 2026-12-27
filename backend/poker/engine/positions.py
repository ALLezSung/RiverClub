"""Position and effective stack use the actual participants, not table capacity."""

from bisect import bisect_left

DEPTHS = ("≤10", "10–20", "20–40", "40–80", "80–150", ">150")


def depth_bucket(depth):
    return DEPTHS[bisect_left((10, 20, 40, 80, 150), depth)]


def effective(stacks, actor):
    return min(stacks[actor], max(c for i, c in enumerate(stacks) if i != actor))


def position(live, sb, bb, actor):
    if len(live) == 2:
        return "HU-BB" if actor == bb else "HU-BTN"
    if actor == sb:
        return "SB"
    if actor == bb:
        return "BB"
    # The last non-blind player occupies the effective button in dead-button hands.
    players = sorted(i for i in live if i not in (sb, bb))
    order = [i for i in players if i > bb] + [i for i in players if i < bb]
    index = order.index(actor)
    if len(order) > 3 and index == 0:
        return "UTG"
    return ("BTN", "CO", "HJ", "LJ", "UTG+1", "UTG+2")[len(order) - index - 1]


def hand_code(hole):
    a, b = sorted(hole, key=lambda c: "AKQJT98765432".index(c[0]))
    return a[0] + b[0] + ("" if a[0] == b[0] else "s" if a[1] == b[1] else "o")
