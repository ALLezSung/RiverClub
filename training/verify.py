"""Exact counterfactual best responses in the training abstraction only."""

import json
from pathlib import Path

from backend.poker.agents.abstraction import BUCKETS, CAPS, node, validate_policy
from training.train import train


def value(policy, cap, hero, rank):
    # Reach tracks opponent private-rank mass conditional on the public path.
    def walk(n, seat, reach):
        acts = n.actions

        def run(act, weights):
            if act == "f":
                return (-n.mine if seat == hero else n.mine) * sum(weights)
            if n.terminal(act):
                return n.theirs * sum(
                    w * ((rank > i) - (rank < i)) for i, w in enumerate(weights)
                )
            return walk(n.advance(act), 1 - seat, weights)

        if seat == hero:
            return max(run(act, reach) for act in acts)
        weights = [
            policy.get(n.key(i), [1 / len(acts)] * len(acts)) for i in range(BUCKETS)
        ]
        return sum(
            run(act, [w * row[j] / sum(row) for w, row in zip(reach, weights)])
            for j, act in enumerate(acts)
        )

    return walk(node(cap, ""), 0, [1 / BUCKETS] * BUCKETS)


def exploitability(policy):
    return {
        cap: round(
            sum(value(policy, cap, h, r) for h in (0, 1) for r in range(BUCKETS))
            / (2 * BUCKETS),
            6,
        )
        for cap in CAPS
    }


if __name__ == "__main__":
    trained = json.loads(Path("backend/poker/agents/policy.json").read_text())
    for iterations, rows in [
        (0, {}),
        (10000, train(10000)),
        (trained["iterations"], validate_policy(trained)),
    ]:
        print(iterations, exploitability(rows))
