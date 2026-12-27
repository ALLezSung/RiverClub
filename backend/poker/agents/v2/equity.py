"""Card-removal-aware equity and pairwise strength for table lookup."""

from dataclasses import dataclass

from .continuation import Continuation
from .ranges import BITS, infer
from .ranks import score


@dataclass(frozen=True, slots=True)
class Equity:
    pair: float
    share: float
    trials: int
    price: float


def estimate(spot, rng, trials, precision):
    rivals = spot.rivals
    num = len(rivals)
    ranges = tuple(infer(spot, i, precision) for i in rivals)
    blocked = sum(BITS[c] for c in spot.board + spot.hole)
    model = Continuation(spot)
    fixed_risk, fixed_amount, fixed_pots = model.fixed
    # Only skip the per-layer loop when all cards contest the same pot.
    simple = (
        not model.thresholds and len(fixed_pots) == 1 and len(fixed_pots[0][1]) == num
    )
    pair = won = risk = amount = 0.0
    others = [0] * num
    fixed = score(spot.board + spot.hole) if len(spot.board) == 5 else None
    for run in range(trials):
        used = blocked
        cards = [None] * num
        # Rotate which opponent receives the first conditional draw.
        for j in range(num):
            k = (run + j) % num
            a, b, mask = ranges[k].draw(rng, used)
            used |= mask
            cards[k] = (a, b)
        if not simple:
            cost, total, layers = (
                model.draw(cards, rng) if model.thresholds else model.fixed
            )
            risk += cost
            amount += total
        board = spot.board
        while len(board) < 5:
            c = rng.randrange(52)
            if BITS[c] & used:
                continue
            board += (c,)
            used |= BITS[c]
        ours = fixed if fixed is not None else score(board + spot.hole)
        for j, hand in enumerate(cards):
            rival = others[j] = score(board + hand)
            pair += (ours > rival) + 0.5 * (ours == rival)
        if simple:
            if ours >= max(others):
                won += 1 / (1 + others.count(ours))
        else:
            for weight, contenders in layers:
                ties = 1
                for k in contenders:
                    if others[k] > ours:
                        break
                    ties += int(others[k] == ours)
                else:
                    won += weight / ties
    if simple:
        won *= fixed_amount
        amount, risk = fixed_amount * trials, fixed_risk * trials
    return Equity(pair / (trials * num), won / amount, trials, risk / amount)
