"""Extract pricing and position from the decision maker's public snapshot."""

from dataclasses import dataclass
from functools import lru_cache

from ...engine.line import decisions
from ...engine.positions import effective, hand_code, position
from ..price import matched_price
from .bundle import load
from .ranks import INDEX


@lru_cache(maxsize=7)
def percentiles(n):
    rates = load()["preflop"]
    # Weight abstract classes by their real combination count.
    order = sorted(
        rates, key=lambda k: (0.58 * rates[k][0] + 0.42 * rates[k][n - 2], k)
    )
    cumulative = 0
    values = {}
    for name in order:
        w = 6 if len(name) == 2 else 4 if name[2] == "s" else 12
        values[name] = (cumulative + w / 2) / 1326
        cumulative += w
    return values


def fraction(d):
    return (d.paid - d.legal["call"]) / max(1, d.pot + d.legal["call"])


@dataclass(frozen=True, slots=True)
class Spot:
    v: dict
    actor: int
    street: int
    n: int
    live: tuple
    rivals: tuple
    hole: tuple
    board: tuple
    pos: str
    depth: float
    spr: float
    price: float
    code: str
    pre: float
    line: tuple
    current: tuple
    attacks: tuple
    initiative: bool
    in_position: bool
    pressure: float

    @classmethod
    def parse(cls, v):
        i = v["actor"]
        seats = v["seats"]
        me = seats[i]
        street = v["street"]
        dealt = [j for j, s in enumerate(seats) if s["playing"]]
        live = tuple(j for j in dealt if not seats[j]["folded"])
        rivals = tuple(j for j in live if j != i)
        pos = position(dealt, v["sb"], v["bb"], i)
        stack = effective(
            [s["bet"] + s["chips"] if k in live else 0 for k, s in enumerate(seats)], i
        )
        big = v["big"]
        stacks = [s["paid"] + s["chips"] for s in seats]
        line = tuple(decisions(stacks, v["events"], v["sb"], big))
        current = tuple(d for d in line if d.street == street)
        attacks = tuple(d for d in current if d.attack)
        prev = next(
            (d.actor for d in reversed(line) if d.attack and d.street < street), None
        )
        code = hand_code(me["hole"])
        q = percentiles(len(dealt))[code]
        order = sorted(live, key=lambda j: (j - v["dealer"] - 1) % len(seats))
        last = next((j for j in reversed(order) if seats[j]["chips"]), None)
        pressure = fraction(attacks[-1]) if attacks else 0.0
        return cls(
            v,
            i,
            street,
            len(dealt),
            live,
            rivals,
            tuple(INDEX[c] for c in me["hole"]),
            tuple(INDEX[c] for c in v["board"]),
            pos,
            stack / big,
            max(0, stack - me["bet"]) / max(big, v["pot"]),
            matched_price(v),
            code,
            q,
            line,
            current,
            attacks,
            prev == i,
            last == i,
            pressure,
        )

    @property
    def can_attack(self):
        legal = self.v["legal"]
        return bool(
            legal["minimum"] or (legal["allin"] and legal["maximum"] > self.v["top"])
        )

    @property
    def covered_raise(self):
        """Can anyone match additional chips beyond the present wager?"""
        return any(
            self.v["seats"][i]["chips"] + self.v["seats"][i]["bet"] > self.v["top"]
            for i in self.rivals
        )

    @property
    def closing(self):
        seat = self.v["seats"][self.actor]
        return not self.covered_raise or (
            not self.can_attack
            and (
                seat["chips"] <= self.v["legal"]["call"]
                or all(not self.v["seats"][j]["chips"] for j in self.rivals)
            )
        )

    @property
    def starting_spr(self):
        previous = self.v["pot"] - sum(s["bet"] for s in self.v["seats"])
        return self.depth * self.v["big"] / max(self.v["big"] * 1.5, previous)
