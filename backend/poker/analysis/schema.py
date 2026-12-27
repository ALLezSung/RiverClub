"""Storage shape and compatibility checks for fixed-size career aggregates."""

from itertools import combinations
from math import isfinite

from ..engine import DECK
from ..engine.positions import DEPTHS, hand_code, position
from ..engine.settlement import LABELS
from .behavior import METRICS

RANKS = ("", *LABELS.values(), "皇家同花顺")
TOTALS = {
    "entries": 0,
    "finished": 0,
    "hands": 0,
    "wins": 0,
    "ranks": 0,
    "profit": None,
    "loss": None,
    "best": "",
    "bb": 0.0,
}
GROUPS = {
    "cards": {hand_code(pair) for pair in combinations(DECK, 2)},
    "by_position": {position(range(n), 0, 1, i) for n in range(2, 9) for i in range(n)},
    "by_depth": set(DEPTHS),
    "by_size": {str(n) for n in range(2, 9)},
    "category": {"口袋对子", "同花连张", "非同花高牌", "其他"},
    "made": set(RANKS[1:]),
}


class DamagedCareer(ValueError):
    """Only an explicitly confirmed reset can replace this aggregate."""


def blank(generation="initial"):
    return dict(
        schema=1,
        generation=generation,
        last="",
        totals=TOTALS.copy(),
        metrics={k: [0, 0] for k in METRICS},
        sizes=[[0] * 4 for _ in range(4)],
        **{name: {} for name in GROUPS},
    )


def validate_book(book):
    """Refuse malformed counters before writing or exporting a stored career."""
    if (
        not isinstance(book, dict)
        or type(book.get("schema")) is not int
        or book["schema"] != 1
    ):
        raise ValueError("请用兼容的版本打开玩家档案")

    def require(ok):
        if not ok:
            raise ValueError("玩家档案累计数据异常")

    def count(v):
        return type(v) is int and v >= 0

    def number(v):
        return type(v) in (int, float) and isfinite(v)

    require(isinstance(book["generation"], str) and isinstance(book["last"], str))
    t = book["totals"]
    require(t.keys() == TOTALS.keys())
    require(t["best"] in RANKS and number(t["bb"]))
    require(all(count(t[k]) for k in ("hands", "entries", "finished", "ranks", "wins")))
    require(t["wins"] <= t["finished"] <= t["hands"] and t["entries"] <= t["hands"])
    non_champions = t["finished"] - t["wins"]
    require(2 * non_champions <= t["ranks"] - t["wins"] <= 8 * non_champions)
    for field, sign in (("profit", 1), ("loss", -1)):
        pair = t[field]
        if pair is not None:
            require(
                isinstance(pair, list)
                and len(pair) == 2
                and type(pair[0]) is int
                and number(pair[1])
            )
            require(pair[0] * sign > 0 and pair[1] * sign > 0)
    metrics = book["metrics"]
    require(metrics.keys() == METRICS.keys())
    for key, pair in metrics.items():
        require(isinstance(pair, list) and len(pair) == 2)
        hit, n = pair
        require(number(hit) and hit >= 0 and count(n))
        if key not in ("开池尺度", "3-Bet 尺度"):
            require(count(hit) and (key == "AF" or hit <= n))
    require(metrics["VPIP"][1] == metrics["PFR"][1] == t["hands"])
    require(metrics["PFR"][0] <= metrics["VPIP"][0])
    require(metrics["WTSD"][0] == metrics["W$SD"][1])
    require(metrics["WTSD"][1] == metrics["WWSF"][1])
    require(len(book["sizes"]) == 4)
    for row in book["sizes"]:
        require(len(row) == 4 and all(map(count, row)))
    for group, allowed in GROUPS.items():
        rows = book[group]
        require(rows.keys() <= allowed)
        total = metrics["W$SD"][1] if group == "made" else t["hands"]
        for row in rows.values():
            require(row.keys() == {"n", "vpip", "pfr", "wins", "bb"})
            require(all(count(row[k]) for k in ("n", "vpip", "pfr", "wins")))
            require(
                number(row["bb"])
                and 0 < row["n"]
                and row["pfr"] <= row["vpip"] <= row["n"]
                and row["wins"] <= row["n"]
            )
        require(sum(r["n"] for r in rows.values()) == total)
        if group == "made":
            require(sum(r["wins"] for r in rows.values()) == metrics["W$SD"][0])
            require(max(rows, key=RANKS.index, default="") == t["best"])
        else:
            require(sum(r["vpip"] for r in rows.values()) == metrics["VPIP"][0])
            require(sum(r["pfr"] for r in rows.values()) == metrics["PFR"][0])
    # Schema 1 predates the optional first-decision counters.
    if "choices" in book:
        c = book["choices"]
        require(
            all(
                count(c[k]) for k in ("n", "expected", "entries", "can_raise", "raises")
            )
        )
        require(c["expected"] <= 100 * c["n"])
        require(c["raises"] <= c["can_raise"] <= c["entries"] <= c["n"] <= t["hands"])
