"""External-sampling MCCFR. Two players, one betting street, 12 private
strength buckets, equal effective stacks, five bets, two opening sizes.
The average policy is exported, not the last iterate. No network or real hands.
"""

import argparse
import json
import random
import time
from collections import defaultdict
from pathlib import Path

from backend.poker.agents.abstraction import (
    BUCKETS,
    CAPS,
    SCHEMA,
    node,
    validate_policy,
)


def train(samples, seed=17):
    rng = random.Random(seed)
    regrets, totals = {}, {}
    seen = defaultdict(int)

    def walk(n, seat):
        actions = n.actions
        key = n.key(cards[seat])
        if key not in regrets:
            regrets[key] = [0.0] * len(actions)
            totals[key] = [0.0] * len(actions)
        reg = regrets[key]
        pos = [max(0.0, x) for x in reg]
        total = sum(pos)
        probs = [x / total for x in pos] if total else [1 / len(actions)] * len(actions)

        def play(act):
            if act == "f":
                return -n.mine
            if n.terminal(act):
                return n.theirs * (
                    (cards[seat] > cards[1 - seat]) - (cards[seat] < cards[1 - seat])
                )
            return -walk(n.advance(act), 1 - seat)

        if seat != traverser:
            if iteration >= samples // 10:
                seen[key] += 1
                for j, p in enumerate(probs):
                    totals[key][j] += p
            v = rng.random()
            for j, p in enumerate(probs):
                v -= p
                if v <= 0:
                    return play(actions[j])
            return play(actions[-1])
        pay = [play(act) for act in actions]
        ev = sum(x * p for x, p in zip(pay, probs))
        for j, x in enumerate(pay):
            reg[j] += x - ev
        return ev

    for iteration in range(samples):
        cap = rng.choice(CAPS)
        cards = rng.randrange(BUCKETS), rng.randrange(BUCKETS)
        traverser = iteration % 2
        walk(node(cap, ""), 0)
    return {k: [round(x / seen[k], 6) for x in v] for k, v in totals.items() if seen[k]}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--samples", type=int, default=600000)
    args = ap.parse_args()
    t = time.perf_counter()
    policy = train(args.samples)
    out = Path(__file__).parents[1] / "backend/poker/agents/policy.json"
    bundle = dict(schema=SCHEMA, iterations=args.samples, policy=policy)
    validate_policy(bundle)
    tmp = out.with_suffix(".tmp")
    tmp.write_text(json.dumps(bundle, sort_keys=True), encoding="utf8")
    tmp.replace(out)
    print(len(policy), "information sets in", round(time.perf_counter() - t, 2), "s")
