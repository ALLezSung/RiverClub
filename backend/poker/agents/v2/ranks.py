"""Pure-Python rollout evaluator. Only PokerKit adjudicates an actual pot."""

from itertools import combinations

from ...engine.positions import hand_code

CARDS = tuple(r + s for s in "shdc" for r in "23456789TJQKA")
INDEX = {card: i for i, card in enumerate(CARDS)}
BIT = tuple(1 << (i % 13) for i in range(52))
SUIT = tuple(i // 13 for i in range(52))
ALL = tuple(range(52))
HANDS = {hand_code([CARDS[i], CARDS[j]]): (i, j) for i, j in combinations(ALL, 2)}
RUNS = tuple((31 << i, i + 6) for i in range(8, -1, -1)) + ((4111, 5),)
STRAIGHT = tuple(
    next((hi for run, hi in RUNS if bits & run == run), 0) for bits in range(8192)
)
HIGH = tuple(1 << (x.bit_length() - 1) if x else 0 for x in range(8192))
CATEGORY = 1 << 26


def _keep(mask, n):
    while mask.bit_count() > n:
        mask &= mask - 1
    return mask


TWO, THREE, FIVE = (tuple(_keep(i, n) for i in range(8192)) for n in (2, 3, 5))


def score(cards):
    """Five to seven distinct integer cards, compared by category and kicker masks."""
    seen = pairs = trips = quads = 0
    colors = [0, 0, 0, 0]
    for card in cards:
        bit = BIT[card]
        quads |= trips & bit
        trips |= pairs & bit
        pairs |= seen & bit
        seen |= bit
        colors[SUIT[card]] |= bit
    for mask in colors:
        if mask.bit_count() >= 5:
            straight = STRAIGHT[mask]
            return 8 * CATEGORY + straight if straight else 5 * CATEGORY + FIVE[mask]
    if quads:
        return 7 * CATEGORY + (quads << 13) + HIGH[seen ^ quads]
    if trips and pairs != HIGH[trips]:
        trip = HIGH[trips]
        return 6 * CATEGORY + (trip << 13) + HIGH[pairs ^ trip]
    if STRAIGHT[seen]:
        return 4 * CATEGORY + STRAIGHT[seen]
    if trips:
        return 3 * CATEGORY + (trips << 13) + TWO[seen ^ trips]
    if pairs:
        if pairs & (pairs - 1):
            top = TWO[pairs]
            return 2 * CATEGORY + (top << 13) + HIGH[seen ^ top]
        return CATEGORY + (pairs << 13) + THREE[seen ^ pairs]
    return FIVE[seen]
