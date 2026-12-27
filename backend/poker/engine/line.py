"""Reconstruct public prices from a single hand. This never needs anyone's cards."""

from dataclasses import dataclass

from .betting import legal_actions, raised


@dataclass(frozen=True, slots=True)
class Decision:
    street: int
    actor: int
    move: str
    target: int
    paid: int
    pot: int
    top: int
    increment: int
    number: int
    legal: dict
    against_shove: bool
    able: tuple[int, ...]

    @property
    def attack(self):
        return self.target > self.top

    @property
    def full(self):
        return self.attack and self.target - self.top >= self.increment

    @property
    def flat(self):
        return not self.attack and self.paid > 0

    @property
    def may_raise(self):
        return self.legal["minimum"] is not None or (
            self.legal["allin"] and self.legal["maximum"] > self.top
        )


def decisions(stacks, events, sb, big):
    """Only voluntary actions are yielded, including a voluntary short call."""
    forced = 1 + int(sb >= 0)
    n = len(stacks)
    chips = list(stacks)
    folded = set()
    street = -1
    pot = 0
    for index, (st, i, move, total) in enumerate(events):
        if st != street:
            street = st
            bets = [0] * n
            faced = [-1] * n
            top = 0 if st else big
            inc = big
            level = int(not st)
            shove = False
        added = total - bets[i]
        if index >= forced:
            able = tuple(j for j, c in enumerate(chips) if c and j not in folded)
            if len(able) == 1:
                top = max(b for j, b in enumerate(bets) if j not in folded)
            legal = legal_actions(
                chips[i], bets[i], faced[i], top, inc, big, level, len(able)
            )
            yield Decision(
                st,
                i,
                move,
                total,
                added,
                pot,
                top,
                inc,
                level,
                legal,
                shove and legal["fold"],
                able,
            )
            if total > top:
                top, inc, level = raised(top, inc, level, total)
                shove = move == "All in"
            if move == "Fold":
                folded.add(i)
            faced[i] = top
        bets[i] = total
        chips[i] -= added
        pot += added
