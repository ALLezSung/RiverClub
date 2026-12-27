"""Project one settled hand onto independent, bounded accumulators."""

from dataclasses import dataclass

from ..engine.line import decisions
from ..engine.positions import depth_bucket, effective, hand_code, position
from ..engine.public import table_view
from .behavior import METRICS, SECTIONS, mark, update
from .portrait import observe_choice, portrait
from .schema import GROUPS, RANKS, blank

__all__ = (
    "GROUPS",
    "RANKS",
    "Result",
    "accumulate",
    "blank",
    "category",
    "portrait",
    "report",
)


@dataclass(frozen=True, slots=True)
class Result:
    """No private opposing cards, styles, model identifiers or undealt cards."""

    stacks: tuple
    events: tuple
    sb: int
    bb: int
    big: int
    code: str
    net: int
    label: str
    place: int
    saw: bool
    showdown: bool

    @classmethod
    def from_game(cls, g):
        hero = g.seats[0]
        if not (g.done and hero.hole):
            return None
        saw = bool(g.board) and not any(
            st == 0 and i == 0 and m == "Fold" for st, i, m, _ in g.events
        )
        show = g.show and not hero.folded
        label = hero.label if show else ""
        if label == "同花顺":
            label = table_view(g)["seats"][0]["label"]
        return cls(
            tuple(s.chips + s.paid - s.won for s in g.seats),
            tuple(tuple(e) for e in g.events),
            g.sb,
            g.bb,
            g.big,
            hand_code(hero.hole),
            hero.won - hero.paid,
            label,
            hero.rank or int(len(g.alive()) == 1),
            saw,
            show,
        )


def category(code):
    if len(code) == 2:
        return "口袋对子"
    ranks = "AKQJT98765432A"
    if code.endswith("s") and (code[:2] in ranks or code.startswith("A2")):
        return "同花连张"
    if code.endswith("o") and code[1] in "AKQJT":
        return "非同花高牌"
    return "其他"


def accumulate(book, hand, first):
    if hand.code not in GROUPS["cards"]:
        raise ValueError("起手牌类别无效")
    t = book["totals"]
    value = hand.net / hand.big
    t["entries"] += int(first)
    t["hands"] += 1
    t["finished"] += int(bool(hand.place))
    t["wins"] += int(hand.place == 1)
    t["ranks"] += hand.place
    t["bb"] += value
    if hand.net > 0 and (not t["profit"] or hand.net > t["profit"][0]):
        t["profit"] = [hand.net, value]
    if hand.net < 0 and (not t["loss"] or hand.net < t["loss"][0]):
        t["loss"] = [hand.net, value]
    if RANKS.index(hand.label) > RANKS.index(t["best"]):
        t["best"] = hand.label
    live = [i for i, n in enumerate(hand.stacks) if n > 0]
    pos = position(live, hand.sb, hand.bb, 0)
    depth = depth_bucket(effective(hand.stacks, 0) / hand.big)
    actions = list(decisions(hand.stacks, hand.events, hand.sb, hand.big))
    stats = book["metrics"]
    vpip, pfr = update(stats, book["sizes"], actions, 0, pos, hand.big, hand.bb)
    first_choice = next((d for d in actions if d.street == 0 and d.actor == 0), None)
    if first_choice is not None:
        observe_choice(book, first_choice, len(live), pos, depth)
    mark(stats, "WTSD", hand.showdown, hand.saw)
    mark(stats, "W$SD", hand.net > 0, hand.showdown)
    mark(stats, "WWSF", hand.net > 0, hand.saw)
    keys = dict(
        cards=hand.code,
        by_position=pos,
        by_depth=depth,
        by_size=str(len(live)),
        category=category(hand.code),
    )
    if hand.showdown:
        keys["made"] = hand.label
    for group, key in keys.items():
        row = book[group].setdefault(key, dict(n=0, vpip=0, pfr=0, wins=0, bb=0.0))
        row["n"] += 1
        row["vpip"] += int(vpip)
        row["pfr"] += int(pfr)
        row["wins"] += int(hand.net > 0)
        row["bb"] += value


def report(book):
    public = {k: book[k] for k in ("totals", "metrics", "sizes", *GROUPS)}
    return public | {
        "portrait": portrait(book),
        "definitions": METRICS,
        "sections": SECTIONS,
    }
