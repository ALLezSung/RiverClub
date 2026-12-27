"""Deterministic enumeration of the 169 suit-isomorphic starting hands.
The seven columns are independent of the order in which pool workers finish.
"""

from random import Random

from backend.poker.agents.v2.ranks import ALL, HANDS, score


def estimate(job):
    code, rounds, seed = job
    rng = Random(f"{seed}/{code}")
    hole = HANDS[code]
    pool = [i for i in ALL if i not in hole]
    total = [0.0] * 7
    for _ in range(rounds):
        draw = rng.sample(pool, 19)
        board = tuple(draw[:5])
        value = score(board + hole)
        tied = 1
        for j in range(7):
            opponent = score((*board, draw[5 + 2 * j], draw[6 + 2 * j]))
            if opponent > value:
                break
            tied += int(opponent == value)
            total[j] += 1 / tied
    return code, [round(v / rounds, 7) for v in total]
