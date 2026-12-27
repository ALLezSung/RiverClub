"""Blend an abstract average policy with real-stack pricing and multiway equity.

The solver models heads-up private strength, not actual community cards.
The corrections here are explicit approximations, not equilibrium guarantees.
"""

from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from itertools import combinations
from random import Random

from .actions import project
from .bundle import load
from .chart import lookup
from .equity import Equity, estimate
from .game import FRACTIONS
from .profiles import LEVELS, STYLES
from .ranks import ALL, score
from .spot import Spot
from .texture import board_info, features

WIDTH = {
    "UTG": 0.165,
    "UTG+1": 0.185,
    "LJ": 0.21,
    "HJ": 0.245,
    "CO": 0.315,
    "BTN": 0.46,
    "SB": 0.43,
    "BB": 0.25,
    "HU-BTN": 0.81,
    "HU-BB": 0.48,
}


def clip(x):
    return max(0.0, min(1.0, x))


def band(x, r=0.1):
    """Continuous mixing window around a marginal decision."""
    return clip(0.5 + 0.5 * x / r)


@dataclass(frozen=True, slots=True)
class Plan:
    fold: float
    attack: float
    size: float
    shove: float = 0.0


def preflop(s, equity, skill, style, row, confidence):
    free = s.price == 0
    size_class = len(s.attacks)
    opened = bool(size_class)
    limps = sum(d.flat for d in s.current)
    q = s.pre
    premium = s.code in ("AA", "KK")
    suited = s.code.endswith("s")
    pair = len(s.code) == 2
    playable = (0.05 * suited + 0.11 * pair) * min(s.depth / 28, 1.0)
    chart_attack = sum(w for k, w in row.items() if k not in "fc")
    attack_bias = style.aggression + skill.aggression
    wide = style.width + skill.loosen
    alpha = 0.21 * confidence
    short = clip((21 - s.depth) / 14)
    if not opened and s.closing:
        # Calling a forced blind that already commits the last rival is a
        # priced showdown, not a choice of opening range.
        edge = equity.share - equity.price + skill.price_error + style.calls
        return Plan(1 - band(edge, 0.025), 0.0, 1.0)
    if not opened:
        width = WIDTH[s.pos] + wide
        if s.n <= 4 and s.n != 2:
            width += 0.035
        if not skill.discipline == 1:
            width += (0.37 - WIDTH[s.pos]) * (1 - skill.discipline) * 0.7
        width += 0.08 * short
        enter = 1.0 if free else band(q + playable + width - 1, 0.095)
        if limps:
            enter = clip(enter + 0.08 * band(q - 0.36) * min(limps, 3))
        if free:
            raise_rate = clip(
                0.04
                + 0.80 * band(q - 0.82, 0.15)
                + attack_bias * 0.56
                + 0.02 * style.bluff
            )
        else:
            raise_rate = (
                0.87
                - 0.19 * (s.n == 2)
                - 0.14 * min(2, limps)
                + attack_bias
                - 0.62 * style.calls
            )
        base = clip(raise_rate)
        aggressive = clip((1 - alpha) * base + alpha * chart_attack)
        if not free and 0.10 < q < 0.8:
            enter = clip(enter + alpha * 0.22 * (1 - row.get("f", 0) - enter))
        if premium:
            enter = 1.0
            aggressive = max(0.87, aggressive)
        size = 0.51 if s.depth < 22 else 0.62 if s.in_position else 0.70
        if limps:
            size += 0.08
    else:
        # Price drives close decisions, rank gates aggressive re-entry.
        blind = s.pos in ("BB", "HU-BB")
        if size_class == 1:
            width = (
                0.60
                if s.n == 2
                else 0.41
                if blind
                else 0.275
                if s.in_position
                else 0.19
            )
            width += 0.45 * (0.28 - s.price) - 0.025 * max(
                0, min(7, s.v["top"] / s.v["big"]) - 2.5
            )
        elif size_class == 2:
            width = 0.115 + 0.055 * (s.n <= 3) + 0.06 * s.in_position
        else:
            width = 0.045 + 0.045 * (s.n == 2)
        width += wide * (0.90 if size_class == 1 else 0.44) + 0.065 * short
        enter = band(
            q + playable * 0.58 + width - 1, 0.105 if size_class == 1 else 0.066
        )
        if s.price < 0.15:
            enter = max(enter, 0.96 * band(q - 0.27, 0.21))
        threshold = (
            (0.84 if s.n == 2 else 0.886)
            if size_class == 1
            else 0.948
            if size_class == 2
            else 0.982
        )
        value = band(q - threshold + 0.02 * short, 0.057)
        semibluff = (0.12 if suited and s.code[0] == "A" else 0.043) * style.bluff
        aggressive = clip(0.82 * value + semibluff + attack_bias * 0.73)
        aggressive = clip((1 - alpha) * aggressive + alpha * chart_attack)
        if equity is not None:
            edge = equity.share - equity.price + skill.price_error + style.calls
            if s.closing:
                enter = band(edge, 0.035)
            elif s.pressure >= 1.2 or size_class > 1:
                enter = enter * 0.42 + band(edge - 0.065, 0.095) * 0.58
            if edge < -0.17 and equity.price > 0.23 and not premium:
                enter = 0.0
        # A short all-in can leave most of the pot heads-up. A weak opening
        # percentile must not override a priced call with no further betting.
        if (
            not s.closing
            and s.price > 0.21
            and q < 0.17
            and (len(s.rivals) > 1 or size_class > 1)
        ):
            enter = 0.0
        if premium:
            enter = 1.0
            aggressive = max(aggressive, 0.88)
        size = 0.78 if s.in_position else 0.94
    if s.code == "AA" and s.can_attack:
        aggressive = max(aggressive, 0.94)
    if not s.closing and 0 < s.price < 0.08:
        enter = max(enter, 0.94)
    shove = clip((14 - s.depth) / 6)
    if opened and s.spr < 2.1:
        shove = max(0.82, shove)
    if s.depth <= 10 and band(q - 0.55, 0.2) > 0.5:
        aggressive = max(0.8, aggressive)
    return Plan(1 - enter, enter * aggressive, size * style.size, shove)


@lru_cache(maxsize=384)
def board_locked(board, hole):
    """A guaranteed split is a call even when a noisy price model disagrees."""
    board_value = score(board)
    if score(board + hole) > board_value:
        return False
    left = [c for c in ALL if c not in board and c not in hole]
    return all(score(board + pair) <= board_value for pair in combinations(left, 2))


@lru_cache(maxsize=384)
def outright_nuts(board, hole):
    """No unseen two-card combination can tie us or beat us."""
    value = score(board + hole)
    left = [c for c in ALL if c not in board and c not in hole]
    return all(score(board + pair) < value for pair in combinations(left, 2))


def postflop(s, equity, skill, style, row, confidence):
    tex = board_info(s.board)
    made = features(tex, *s.hole)
    river = s.street == 3
    if river and board_locked(s.board, s.hole):
        return Plan(0.0, 0.0, 1.0)
    # Closing the action with the unique nuts cannot induce another bet.
    # Preserve the option to trap when another player is still to act.
    if river and s.can_attack and s.covered_raise and equity.share > 0.999:
        closing = (
            not s.price
            and s.in_position
            or s.price
            and all(
                not s.v["seats"][j]["chips"] or s.v["seats"][j]["bet"] >= s.v["top"]
                for j in s.rivals
            )
        )
        if closing and outright_nuts(s.board, s.hole):
            return Plan(0.0, 1.0, 0.85 * style.size, 0.9 if s.spr < 1.6 else 0.0)
    n = len(s.rivals)
    strength = equity.share
    draw = made.draw if not river else 0.0
    pressure = style.pressure * (1 if s.initiative else 0.46)
    bias = style.aggression + skill.aggression + pressure
    chart_attack = sum(w for k, w in row.items() if k not in "fc")
    alpha = (0.43 if n == 1 else 0.24) * confidence * skill.discipline
    if not s.price:
        value = band(strength - (0.635 if n == 1 else 0.52), 0.16)
        probe = (
            0.054 + 0.077 * s.in_position + 0.095 * s.initiative + 0.065 * made.blocker
        ) * (1 - 0.38 * tex.wet)
        bluff = clip((probe + draw * 0.91) * style.bluff / (1 + 0.67 * (n - 1)))
        play = value * 0.86 + (1 - value) * bluff + bias * 0.61
        rate = clip((1 - alpha) * clip(play) + alpha * chart_attack)
        if strength > 0.90:
            rate = max(0.79 if river else 0.72, rate)
        if strength > 0.985:
            rate = max(0.96 if river else 0.86, rate)
        if strength < 0.12 and n > 1 and not draw:
            rate *= 0.31
        if strength < 0.05 and river:
            rate = min(rate, 0.21 * style.bluff / (n * n))
        size = (0.41 if tex.wet < 0.5 else 0.64) + 0.17 * (strength > 0.78 or river)
        return Plan(
            0.0,
            rate,
            size * style.size,
            0.6 if s.spr < 0.9 and strength > 0.66 else 0.0,
        )
    # Multiway share is already weighted by every contestable side pot.
    price = equity.price
    edge = strength - price + skill.price_error + style.calls
    if s.closing:
        take = band(edge, 0.027)
        if strength < 0.06 and price > 0.15:
            take = 0.0
        if strength >= 0.985:
            take = 1.0
        return Plan(1 - take, 0.0, 0.68)
    tax = (
        0.018
        + 0.018 * (n > 1)
        + 0.02 * min(2, s.pressure)
        + 0.024 * (not s.in_position)
    ) * (0.56 if river else 1.0)
    # On a heads-up board, estimated equity has already been conditioned on
    # the opponent betting. Avoid charging the full abstract fold rate again.
    hu = s.n == 2
    defense = alpha * (0.34 if hu else 0.66)
    take = band(edge - tax * (0.42 if hu else 1.0) + 0.15 * draw, 0.105)
    take = clip((1 - defense) * take + defense * (1 - row.get("f", 0)))
    if strength >= 0.80 or price <= 0.055:
        take = 1.0
    if edge < -0.16 and price > 0.2 or strength < 0.045 and price > 0.15:
        take = 0.0
    value = band(strength - (0.80 if n == 1 else 0.72), 0.14)
    bluff = (0.02 + 0.09 * made.blocker + 0.45 * draw) * style.bluff / n
    aggression = clip(value * 0.78 + (1 - value) * bluff + bias * 0.41)
    rate = clip((1 - alpha) * aggression + alpha * chart_attack)
    if strength > 0.985:
        rate = max(0.92, rate)
    size = (0.68 + 0.12 * tex.wet + 0.08 * river) * style.size
    return Plan(
        1 - take, take * rate, size, 0.84 if s.spr < 1.5 and strength > 0.78 else 0.0
    )


def bet_sizes(plan, row, confidence, spot, style):
    # The binding rule for short shoves, maximums and equivalent targets is
    # centralized in actions.project(), shared by evaluation and play.
    table_weight = (0.34 if spot.street else 0.14) * confidence
    choices = [(plan.size, (1 - plan.shove) * (1 - table_weight)), (None, plan.shove)]
    for code, p in row.items():
        if code in FRACTIONS:
            choices.append(
                (FRACTIONS[code] * style.size, p * table_weight * (1 - plan.shove))
            )
        elif code == "a" and spot.spr < 2.5:
            choices.append((None, p * table_weight))
    return choices


def distribution(view, mode, seed, *, stats=None, trials=None, review=False):
    if stats is None:
        stats = Counter()
    s = Spot.parse(view)
    skill = LEVELS[mode]
    style = STYLES[view.get("style", "balanced")]
    budget = skill.samples if trials is None else trials
    if type(budget) is not int or budget < 1:
        raise ValueError("invalid sampling budget")
    rng = Random(seed)
    equity = None
    if not s.street and s.closing and s.n == 2 and not s.current:
        # With one opposing blind and no voluntary action its range is uniform.
        share = load()["preflop"][s.code][0]
        equity = Equity(share, share, 0, s.price)
    elif (
        s.street
        or s.closing
        or (s.attacks and (s.pressure >= 1.2 or len(s.attacks) > 1))
    ):
        equity = estimate(s, rng, budget, skill.precision)
        stats["draws"] += budget
    quality = s.pre if not s.street else 0.59 * equity.pair + 0.41 * equity.share
    row, confidence = lookup(s, quality, stats)
    make = postflop if s.street else preflop
    plan = make(s, equity, skill, style, row, confidence)
    sizes = bet_sizes(plan, row, confidence, s, style)
    options = project(s, plan.fold, plan.attack, sizes, stats)
    if review and equity is None:
        equity = estimate(s, rng, budget, skill.precision)
    return options, equity


def sample(options, seed):
    # Independent stream: adding a rollout must not change the sampling variate.
    x = Random(f"action/{seed}").random()
    for choice, p in options.items():
        x -= p
        if x <= 0:
            return choice
    return next(reversed(options))


def choose(view, mode, seed, *, stats=None, trials=None):
    options, _ = distribution(view, mode, seed, stats=stats, trials=trials)
    return sample(options, seed)
