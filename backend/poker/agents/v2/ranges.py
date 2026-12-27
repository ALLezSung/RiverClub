"""A fresh opponent distribution per decision, conditioned only on this hand."""

from bisect import bisect_right
from dataclasses import dataclass
from functools import lru_cache
from itertools import accumulate, combinations

from ...engine.positions import hand_code, position
from .ranks import ALL, CARDS
from .spot import fraction, percentiles
from .texture import board_info, features

COMBOS = tuple(
    (a, b, (1 << a) | (1 << b), hand_code((CARDS[a], CARDS[b])))
    for a, b in combinations(ALL, 2)
)
BITS = tuple(1 << c for c in ALL)


def clamp(x):
    return min(1.0, max(0.0, x))


@lru_cache(maxsize=128)
def prior(threshold, flat):
    """A quantized preflop band is cheap to reuse across unrelated boards."""
    strength = percentiles(5)

    def weight(code):
        if threshold <= 0:
            return 1.0
        q = strength[code]
        slope = min(0.22, max(0.06, (1 - threshold) * 0.72))
        ramp = clamp((q - threshold) / slope + 0.48)
        value = 0.028 + 0.972 * ramp
        if flat and q > 0.945:
            value *= 0.54
        return value

    weights = {k: weight(k) for k in strength}
    return tuple(accumulate(weights[k] for _, _, _, k in COMBOS))


@dataclass(frozen=True, slots=True)
class Observation:
    texture: object
    force: float

    def weight(self, a, b):
        made = features(self.texture, a, b)
        value = min(1.0, made.strength + made.draw)
        if self.force < 0:
            return 1.0 - 0.46 * clamp((value - 0.63) / 0.33)
        if self.force == 0:
            return 0.28 + 0.70 * clamp((value - 0.17) / 0.44) - 0.16 * (value > 0.87)
        # Large bets and raises polarize. A missed draw is possible.
        bluff = 0.15 + 0.11 * made.blocker + 0.07 * (made.draw > 0.08)
        return min(1.0, bluff + 0.85 * clamp((value - 0.23 - 0.25 * self.force) / 0.43))


@dataclass(slots=True)
class Range:
    cdf: tuple
    observations: tuple
    precision: float

    def weight(self, a, b):
        result = 1.0
        for obs in self.observations:
            result *= obs.weight(a, b)
        return 1 - self.precision + self.precision * result**0.73

    def draw(self, rng, blocked):
        """Draw from the prior conditional on blockers and observed actions."""
        cdf = self.cdf
        for _ in range(128):
            a, b, mask, _ = COMBOS[bisect_right(cdf, rng.random() * cdf[-1])]
            if mask & blocked:
                continue
            if not self.observations or rng.random() < self.weight(a, b):
                return a, b, mask

        # Rare, heavily blocked ranges. Reusing rejected draws weights each
        # hand by an extra (1 - likelihood). Rebuild the conditional CDF once.
        candidates, weights = [], []
        previous = 0.0
        for (a, b, mask, _), cumulative in zip(COMBOS, cdf, strict=True):
            prior_mass = cumulative - previous
            previous = cumulative
            if mask & blocked or not prior_mass:
                continue
            candidates.append((a, b, mask))
            weights.append(prior_mass * self.weight(a, b))
        return rng.choices(candidates, weights=weights)[0]


def infer(spot, actor, precision):
    """Keep one observation per street; never read a rival's hand or style."""
    if precision == 0:
        return Range(prior(0, False), (), 0)
    threshold = 0.0
    flat = False
    played = [j for j, s in enumerate(spot.v["seats"]) if s["playing"]]
    pos = position(played, spot.v["sb"], spot.v["bb"], actor)
    post = {}
    for d in spot.line:
        if d.actor != actor:
            continue
        if d.street:
            force = (
                min(1.0, 0.28 + 0.33 * fraction(d) + 0.23 * (d.number > 0))
                if d.attack
                else 0.0
                if d.flat
                else -1.0
            )
            tex = board_info(spot.board[: d.street + 2])
            post[d.street] = Observation(tex, force)
        elif d.attack:
            q = (
                0.33
                if len(played) == 2
                else 0.48
                if pos in ("CO", "BTN", "SB")
                else 0.61
            )
            if d.number >= 2:
                q = 0.78 if d.number == 2 else 0.87
            if d.target > 6 * spot.v["big"]:
                q += 0.06
            if d.move == "All in" and d.target <= 11 * spot.v["big"]:
                q -= 0.18
            elif d.target > 12 * spot.v["big"]:
                # Deep preflop overbets are distinct from short-stack shoves.
                # A soft floor still allows bluffs and non-premium hands.
                depth = d.target / spot.v["big"]
                floor = (0.52 if len(played) == 2 else 0.66) + min(
                    0.21, (depth - 12) / 165
                )
                q = max(q, floor)
            threshold = max(threshold, q)
            flat = False
        elif d.flat:
            q = 0.22 if d.number < 2 else 0.39 if d.number == 2 else 0.68
            if d.move == "All in":
                q += 0.06
            threshold = max(threshold, q)
            flat = True
    # Heads-up blind battles have wide and overlapping ranges. Repeated
    # public bets are correlated evidence; do not compound them at full weight.
    hu = len(played) == 2 and bool(spot.street)
    key = round(threshold * precision * (0.60 if hu else 1.0), 2)
    reads = tuple(post.values())
    return Range(
        prior(key, flat),
        reads if precision > 0.75 else reads[-1:],
        precision * (0.55 if hu else 1.0),
    )
