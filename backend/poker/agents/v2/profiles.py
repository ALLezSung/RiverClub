"""Difficulty changes inference; style changes willingness to take risks."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Skill:
    samples: int
    precision: float
    loosen: float
    aggression: float
    price_error: float
    discipline: float


LEVELS = {
    "easy": Skill(20, 0.15, 0.21, -0.26, 0.073, 0.35),
    "normal": Skill(52, 0.62, 0.065, -0.075, 0.022, 0.75),
    "hard": Skill(112, 1.0, 0.0, 0.0, 0.0, 1.0),
}


@dataclass(frozen=True, slots=True)
class Style:
    width: float = 0.0
    calls: float = 0.0
    aggression: float = 0.0
    bluff: float = 1.0
    pressure: float = 0.0
    size: float = 1.0


STYLES = {
    "balanced": Style(),
    "nit": Style(-0.17, -0.075, -0.06, 0.16, -0.08, 0.89),
    "tag": Style(-0.065, -0.035, 0.14, 0.78, 0.09, 1.07),
    "lag": Style(0.13, 0.02, 0.18, 1.64, 0.15, 1.13),
    "tight_passive": Style(-0.115, -0.036, -0.29, 0.28, -0.13, 0.79),
    "loose_passive": Style(0.16, 0.055, -0.25, 0.65, -0.11, 0.86),
    "station": Style(0.235, 0.12, -0.46, 0.12, -0.22, 0.81),
    "maniac": Style(0.285, 0.025, 0.4, 2.55, 0.23, 1.48),
}
