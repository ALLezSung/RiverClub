"""Deterministic external-sampling MCCFR with an average-policy export."""

from random import Random

from backend.poker.agents.v2.game import REDRAW, Node


class Branch:
    """Compile the tiny game tree once. Row state belongs to one worker."""

    __slots__ = ("node", "width", "children", "state", "seat")

    def __init__(self, node, seat):
        self.node = node
        self.seat = seat
        edges = node.edges()
        self.width = len(edges)
        self.children = []
        self.state = {}
        for child in edges.values():
            if isinstance(child, Node):
                next_seat = 0 if child.path.endswith("/") else 1 - seat
                child = Branch(child, next_seat)
            self.children.append(child)

    def export(self, buckets, rows):
        if self.node.future:
            return
        values = []
        for rank in range(buckets):
            row = self.state.get(rank)
            if not row or not row[2]:
                values.append(None)
            else:
                _, total, seen = row
                values.append([seen, *[round(x / seen, 7) for x in total]])
        rows[self.node.key()] = values
        for child in self.children:
            if isinstance(child, Branch):
                child.export(buckets, rows)


def solve(spec):
    model, cap, buckets, samples, seed = spec
    tree = Branch(Node(model, cap), 0)
    rng = Random(seed)
    chance = rng.random
    warmup = samples // 10

    def walk(branch):
        node = branch.node
        seat = branch.seat
        width = branch.width
        rank = changed[seat] if node.future else cards[seat]
        # Retain the player's previous private observation on street two.
        row = branch.state.get(rank)
        if row is None:
            row = branch.state[rank] = [[0.0] * width, [0.0] * width, 0]
        reg, totals, _ = row
        positive = [x if x > 0 else 0.0 for x in reg]
        z = sum(positive)
        strategy = [x / z for x in positive] if z else [1.0 / width] * width

        def value(child):
            if isinstance(child, Branch):
                return walk(child)
            if child == "fold":
                return -node.mine if seat == traverser else node.mine
            return sign * node.theirs

        if seat != traverser:
            if step >= warmup and not node.future:
                row[2] += 1
                for j, p in enumerate(strategy):
                    totals[j] += p
            x = chance()
            for j, p in enumerate(strategy):
                x -= p
                if x < 0:
                    return value(branch.children[j])
            return value(branch.children[-1])
        vals = [value(child) for child in branch.children]
        ev = sum(a * p for a, p in zip(vals, strategy))
        for j, v in enumerate(vals):
            reg[j] += v - ev
        return ev

    for step in range(samples):
        traverser = step % 2
        cards = (rng.randrange(buckets), rng.randrange(buckets))
        if model == "T":
            final = tuple(
                rng.randrange(buckets) if chance() < REDRAW else a for a in cards
            )
            changed = (cards[0] * buckets + final[0], cards[1] * buckets + final[1])
        else:
            final = cards
        a, b = final[traverser], final[1 - traverser]
        sign = (a > b) - (a < b)
        walk(tree)
    rows = {}
    tree.export(buckets, rows)
    return rows


def gap(rows, buckets, cap):
    """Exact BR gap in the finite final-street abstraction, never full poker."""
    root = Node("R", cap)
    compiled = {}

    def compile_node(n):
        data = rows[n.key()]
        count = len(n.edges())
        policy = [
            [x / sum(row[1:]) for x in row[1:]] if row else [1 / count] * count
            for row in data
        ]
        compiled[n] = tuple(zip(*policy))
        for other in n.edges().values():
            if isinstance(other, Node):
                compile_node(other)

    compile_node(root)

    def best(node, actor, mass):
        vals = []
        for edge, probs in zip(node.edges().values(), compiled[node]):
            weights = mass if hero == actor else [w * p for w, p in zip(mass, probs)]
            if isinstance(edge, Node):
                payoff = best(edge, 1 - actor, weights)
            elif edge == "fold":
                payoff = node.mine * sum(weights) * (-1 if hero == actor else 1)
            else:
                payoff = node.theirs * (sum(weights[:rank]) - sum(weights[rank + 1 :]))
            vals.append(payoff)
        return max(vals) if hero == actor else sum(vals)

    total = 0
    for hero in range(2):
        for rank in range(buckets):
            total += best(root, 0, [1 / buckets] * buckets)
    return total / (2 * buckets)
