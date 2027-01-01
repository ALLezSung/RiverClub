"""Read-only review. Build advice before exposing the optional omniscient display."""

from copy import deepcopy
from threading import Lock

from ..agents.equity import revealed_equity
from ..agents.price import matched_price
from ..agents.reference import reference
from ..engine.public import table_view
from ..engine.replay import apply_event, start_hand, validate_result
from .archive import RULES

STREETS = ("翻牌前", "翻牌", "转牌", "河牌")


class Replay:
    """Retain engine positions only. Never reuse advice or a displayed view."""

    STRIDE = 8

    def __init__(self, hand):
        if (
            not isinstance(hand, dict)
            or type(hand.get("rules")) is not int
            or hand["rules"] != RULES
        ):
            raise ValueError("该手规则版本暂不支持复盘")
        initial = start_hand(hand)
        self.hand = hand
        self.actions = hand["events"][len(initial.events) :]
        self.last = hand["events"][-1][0]
        self.runout = hand["result"]["show"] and self.last < 3
        self.steps = len(self.actions) + 1 + (4 - self.last if self.runout else 0)
        self._points = {0: initial}
        self._recent = None
        self._lock = Lock()

    def _position(self, target):
        # Checkpoints stay immutable. Consume the last working position when
        # advancing, discarding it on a malformed action or failed validation.
        start = max(k for k in self._points if k <= target)
        if self._recent and start < self._recent[0] <= target:
            start, g = self._recent
            self._recent = None
        else:
            g = self._points[start]
            if start < target:
                g = deepcopy(g)
        for i in range(start, target):
            apply_event(g, self.actions[i])
            if (i + 1) % self.STRIDE == 0 and i + 1 < target:
                self._points[i + 1] = deepcopy(g)
        if target == len(self.actions):
            validate_result(g, self.hand)
        elif g.done:
            raise ValueError("收藏在结算后仍有行动")
        elif g.board != self.hand["board"][: len(g.board)]:
            raise ValueError("收藏缺少已发公共牌")
        if target % self.STRIDE:
            self._recent = target, g
        else:
            self._points[target] = g
        return g

    def frame(self, index, omni=False, advisor=reference):
        if type(index) is not int or not 0 <= index < self.steps:
            raise ValueError("复盘步数超出范围")
        count = len(self.actions)
        reveal = (
            self.last + index - count
            if self.runout and count <= index < self.steps - 1
            else None
        )
        # Seeks can overlap on worker threads. Detach the public projection
        # before releasing the game for reuse and running expensive analysis.
        with self._lock:
            g = self._position(min(index, count))
            projected = table_view(g, reveal)
            legal = g.legal()
        price = None
        if legal.get("call"):
            price = matched_price({**projected, "legal": legal})
        # No branch on omni above this line or in the strategy input.
        # The advisor may retain or mutate its input. Never enrich that reference
        # with the display-only cards or a player's chosen configuration.
        advice = (
            advisor(deepcopy(projected))
            if not projected["done"] and reveal is None
            else None
        )
        if reveal is not None:
            projected["equity"] = revealed_equity(projected)
        if not index:
            caption = "发底牌 · 下盲注"
        elif index <= count:
            st, i, name, amount = projected["events"][-1]
            caption = f"{STREETS[st]} · {projected['seats'][i]['name']} {name}" + (
                f" {amount:,}" if name not in ("Check", "Fold") else ""
            )
        elif reveal is not None:
            caption = "提前摊牌 · " + STREETS[reveal]
        else:
            caption = "分池与结算"
        if projected["done"] and index <= count:
            caption += " · 结算"
        if omni:
            for player, seat in zip(
                self.hand["players"], projected["seats"], strict=True
            ):
                seat.update(
                    hole=list(player["hole"]),
                    mode=player["mode"],
                    style=player["style"],
                )
        frame = dict(
            index=index,
            steps=self.steps,
            game=projected,
            caption=caption,
            odds=price,
            advice=advice,
            net=projected["seats"][0]["chips"] - self.hand["players"][0]["start"],
        )
        if index == 0:
            # Frame i precedes action i. Forced blinds are already in the
            # initial position. Only send offsets, never future moves or cards.
            frame["hero_steps"] = [
                i for i, (_, seat, _, _) in enumerate(self.actions) if seat == 0
            ]
        return frame


def review(hand, index, omni=False, advisor=reference):
    return Replay(hand).frame(index, omni, advisor)
