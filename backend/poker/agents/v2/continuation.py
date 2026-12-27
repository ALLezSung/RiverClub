"""Estimate which players yet to respond continue at the current price.

This is a one-action approximation, not a model of later raises. Crucially,
each draw prices a call against the SAME projected commitments as the payout.
"""

from ...engine.positions import hand_code
from ..price import forecast, matched_call
from .ranks import CARDS
from .spot import percentiles
from .texture import board_info, features


class Continuation:
    def __init__(self, spot):
        self.spot = spot
        v = spot.v
        self.thresholds = []
        self.outcomes = {}
        self.tex = board_info(spot.board) if spot.board else None
        self.strengths = percentiles(spot.n)
        if v["legal"]["call"]:
            paid = [s["paid"] for s in v["seats"]]
            paid[spot.actor] += v["legal"]["call"]
            for j, i in enumerate(spot.rivals):
                rival = v["seats"][i]
                cost = min(rival["chips"], v["top"] - rival["bet"])
                if cost <= 0:
                    continue
                # Price the pending player at their own cap. A blind already
                # covering every remaining stack cannot fold to a phantom bet.
                cost, proportion = matched_call(paid, i, cost)
                if not cost:
                    continue
                if self.tex:
                    threshold = 0.16 + 1.12 * proportion
                elif not spot.attacks:
                    threshold = 0.10 + 1.55 * proportion
                else:
                    threshold = (
                        0.35 + 1.12 * proportion + min(0.14, 0.009 * cost / v["big"])
                    )
                self.thresholds.append((j, min(0.963, threshold)))
        self.fixed = self.layers(0)

    def layers(self, folded):
        if folded not in self.outcomes:
            s = self.spot
            live = [s.actor] + [
                i for j, i in enumerate(s.rivals) if not folded & (1 << j)
            ]
            risk, pots = forecast(s.v, s.actor, live)
            self.outcomes[folded] = (
                risk,
                sum(a for a, _ in pots),
                [
                    (a, tuple(j for j, i in enumerate(s.rivals) if i in who))
                    for a, who in pots
                ],
            )
        return self.outcomes[folded]

    def draw(self, cards, rng):
        folded = 0
        for j, threshold in self.thresholds:
            a, b = cards[j]
            if self.tex:
                made = features(self.tex, a, b)
                strength = made.strength + made.draw
            else:
                strength = self.strengths[hand_code((CARDS[a], CARDS[b]))]
            if strength + rng.uniform(-0.085, 0.085) < threshold:
                folded |= 1 << j
        return self.layers(folded)
