"""Shared heads-up, one-street betting abstraction.

History identifies a node, not the number of choices. In particular, crp
(check/open/open pot) and fcr (fold/call/raise) both have length three.
"""

import math
from dataclasses import dataclass
from functools import lru_cache

from ..engine.settings import BET_CAP

CAPS = (4, 16, 100)
BUCKETS = 12
SCHEMA = "hu-street-v1"


@dataclass(frozen=True, slots=True)
class Node:
    cap: int
    history: str = ""
    mine: float = 1.0
    theirs: float = 1.0

    @property
    def facing(self):
        return self.mine < self.theirs

    @property
    def actions(self):
        if not self.facing:
            return "crp"
        depth = len(self.history.lstrip("c"))
        return "fcr" if self.theirs < self.cap and depth < BET_CAP else "fc"

    def terminal(self, action):
        return action == "f" or action == "c" and (self.facing or self.history == "c")

    def key(self, rank):
        return f"{self.cap}:{self.history}:{rank}"

    @lru_cache(maxsize=512)
    def advance(self, action):
        if action not in self.actions or self.terminal(action):
            raise ValueError("invalid abstract action")
        target = (
            self.mine
            if action == "c"
            else min(self.cap, self.theirs * (3 if action == "p" else 2.2))
        )
        return Node(self.cap, self.history + action, self.theirs, target)


@lru_cache(maxsize=512)
def node(cap, history):
    if cap not in CAPS:
        raise ValueError("invalid stack")
    n = Node(cap)
    for act in history:
        n = n.advance(act)
    return n


def validate_policy(data):
    if (
        not isinstance(data, dict)
        or data.get("schema") != SCHEMA
        or not isinstance(data.get("policy"), dict)
        or not data["policy"]
    ):
        raise ValueError("策略表缺失或训练版本不兼容")
    for key, row in data["policy"].items():
        cap, h, rank = key.split(":")
        n = node(int(cap), h)
        if not (
            0 <= int(rank) < BUCKETS
            and n.key(int(rank)) == key
            and type(row) is list
            and len(row) == len(n.actions)
            and all(
                type(p) in (float, int) and 0 <= p <= 1 and math.isfinite(p)
                for p in row
            )
            and math.isclose(sum(row), 1.0, abs_tol=2e-6)
        ):
            raise ValueError("策略概率或动作维度无效 " + key)
    return data["policy"]
