"""Two zero-sum heads-up abstractions. The real action set remains authoritative."""

from dataclasses import dataclass
from functools import lru_cache

from ...engine.settings import BET_CAP

SCHEMA = "river-mccfr-v2"
CAPS = (2, 5, 12, 32, 100)
BUCKETS = (24, 36, 48)
FRACTIONS = {"b": 1 / 3, "h": 2 / 3, "p": 1.0, "x": 1.4}
# R solves a final street, T models a turn and a further river decision.
MODELS = ("R", "T")
REDRAW = 0.22


@dataclass(frozen=True, slots=True)
class Node:
    model: str
    cap: int
    path: str = ""
    mine: float = 1.0
    theirs: float = 1.0

    @property
    def facing(self):
        return self.mine < self.theirs

    @property
    def future(self):
        return "/" in self.path

    @property
    def level(self):
        return len(self.path.split("/")[-1].lstrip("c"))

    def key(self):
        return f"{self.model}:{self.cap}:{self.path}"

    def stakes(self):
        if (
            self.level >= (BET_CAP if self.model == "R" else 2)
            or self.theirs >= self.cap
        ):
            return {}
        # Clip each size once. Multiple fractions that exhaust the stack
        # become one 'a' in training and one canonical all-in at the table.
        if self.model == "T":
            sizes = "h" if self.facing else "bp"
        else:
            sizes = "hp" if self.facing else "bhpx"
        out = {}
        for key in sizes:
            add = max(self.theirs - self.mine, 2 * self.theirs * FRACTIONS[key])
            target = self.theirs + add
            if target >= self.cap - 1e-9:
                out["a"] = float(self.cap)
            elif target not in out.values():
                out[key] = target
        if self.model == "R" and self.cap <= self.theirs * 5.5:
            out["a"] = float(self.cap)
        return out

    @lru_cache(maxsize=8192)
    def edges(self):
        """Prices at the next decision. Terminal labels are in current-seat units."""
        result = {}
        if self.facing:
            result["f"] = "fold"
        if not self.facing and not self.path.endswith("c"):
            result["c"] = Node(
                self.model, self.cap, self.path + "c", self.theirs, self.mine
            )
        elif self.model == "T" and not self.future and self.theirs < self.cap:
            # Return to the out-of-position seat on the second street.
            result["c"] = Node(
                self.model, self.cap, self.path + "c/", self.theirs, self.theirs
            )
        else:
            result["c"] = "show"
        for code, amount in self.stakes().items():
            result[code] = Node(
                self.model, self.cap, self.path + code, self.theirs, amount
            )
        return result


@lru_cache(maxsize=16)
def public_nodes(model, cap):
    """Nodes deployed at runtime. A fresh range is estimated on every new street."""
    nodes = {}

    def visit(n):
        nodes[n.key()] = n
        for child in n.edges().values():
            if isinstance(child, Node) and not child.future:
                visit(child)

    visit(Node(model, cap))
    return nodes


def manifest():
    return dict(
        schema=SCHEMA,
        caps=list(CAPS),
        models=list(MODELS),
        fractions=FRACTIONS,
        redraw=REDRAW,
        bet_cap=BET_CAP,
    )
