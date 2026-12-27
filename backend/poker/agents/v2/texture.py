"""Public board texture, private draw potential and blocker features."""

from dataclasses import dataclass
from functools import lru_cache

from .ranks import BIT, CATEGORY, HIGH, RUNS, SUIT, score


@dataclass(frozen=True, slots=True)
class Texture:
    board: tuple
    ranks: int
    suits: tuple
    paired: bool
    connected: int
    wet: float


@lru_cache(maxsize=192)
def board_info(board):
    ranks = 0
    suits = [0] * 4
    for c in board:
        ranks |= BIT[c]
        suits[SUIT[c]] += 1
    pairs = ranks.bit_count() < len(board)
    connect = max((ranks & run).bit_count() for run, _ in RUNS)
    wet = min(1.0, 0.28 * (max(suits) - 1) + 0.24 * max(0, connect - 2) + 0.10 * pairs)
    return Texture(board, ranks, tuple(suits), pairs, connect, wet)


@dataclass(frozen=True, slots=True)
class Made:
    category: int
    strength: float
    draw: float
    blocker: bool


def features(tex, a, b):
    board = tex.board
    hand = (*board, a, b)
    value = score(hand)
    category = value // CATEGORY
    private = BIT[a] | BIT[b]
    paired = private & tex.ranks
    pocket = BIT[a] == BIT[b]
    top = HIGH[tex.ranks]
    blocker = False
    draw = 0.0
    for card, second in ((a, b), (b, a)):
        count = tex.suits[SUIT[card]]
        flush = count + 1 + (SUIT[card] == SUIT[second])
        if count >= 3 and card % 13 == 12:
            blocker = True
        if flush == 4 and len(board) < 5:
            draw = max(draw, 0.15 + 0.05 * (card % 13 >= 10))
    if len(board) < 5 and category < 4:
        mask = tex.ranks | private
        outs = 0
        for run, _ in RUNS:
            if (run & mask).bit_count() == 4 and run & private & ~tex.ranks:
                outs |= run & ~mask
        if outs:
            draw += 0.13 if outs.bit_count() > 1 else 0.065
    if len(board) == 5 and score(board) == value:
        strength = 0.20
    elif category >= 4:
        strength = 0.93 + 0.014 * (category - 4)
    elif category == 3:
        strength = 0.9 if paired else 0.42
    elif category == 2:
        strength = (
            0.83
            if not tex.paired
            else 0.73
            if paired & top or pocket and private > top
            else 0.49
        )
    elif category == 1:
        if pocket:
            strength = 0.81 if private > top else 0.49
        elif paired:
            strength = 0.75 if paired & top else 0.54
        else:
            strength = 0.31
    else:
        strength = 0.14 + 0.12 * (max(a % 13, b % 13) >= 11)
    return Made(category, strength, min(0.29, draw), blocker)
