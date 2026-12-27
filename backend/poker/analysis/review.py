"""Read-only review. Build advice before exposing the optional omniscient display."""

from copy import deepcopy

from ..agents.equity import revealed_equity
from ..agents.price import matched_price
from ..agents.reference import reference
from ..engine.public import table_view
from ..engine.replay import apply_event, start_hand, validate_result
from .archive import RULES

STREETS = ("翻牌前", "翻牌", "转牌", "河牌")


def review(hand, index, omni=False, advisor=reference):
    if (
        not isinstance(hand, dict)
        or type(hand.get("rules")) is not int
        or hand["rules"] != RULES
    ):
        raise ValueError("该手规则版本暂不支持复盘")
    g = start_hand(hand)
    actions = hand["events"][len(g.events) :]
    count = len(actions)
    last = hand["events"][-1][0]
    runout = hand["result"]["show"] and last < 3
    steps = count + 1 + (4 - last if runout else 0)
    if type(index) is not int or not 0 <= index < steps:
        raise ValueError("复盘步数超出范围")
    for event in actions[:index]:
        apply_event(g, event)
    if index >= count:
        validate_result(g, hand)
    elif g.done:
        raise ValueError("收藏在结算后仍有行动")
    elif g.board != hand["board"][: len(g.board)]:
        raise ValueError("收藏缺少已发公共牌")
    reveal = last + index - count if runout and count <= index < steps - 1 else None
    projected = table_view(g, reveal)
    price = None
    legal = g.legal()
    if legal.get("call"):
        price = matched_price({**projected, "legal": legal})
    # No branch on omni above this line or in the strategy input.
    # The advisor may retain or mutate its input. Never enrich that reference
    # with the display-only cards or a player's chosen configuration.
    advice = advisor(deepcopy(projected)) if not g.done else None
    if reveal is not None:
        projected["equity"] = revealed_equity(projected)
    if not index:
        caption = "发底牌 · 下盲注"
    elif index <= count:
        st, i, name, amount = g.events[-1]
        caption = f"{STREETS[st]} · {g.seats[i].name} {name}" + (
            f" {amount:,}" if name not in ("Check", "Fold") else ""
        )
    elif reveal is not None:
        caption = "提前摊牌 · " + STREETS[reveal]
    else:
        caption = "分池与结算"
    if projected["done"] and index <= count:
        caption += " · 结算"
    if omni:
        for player, seat in zip(hand["players"], projected["seats"], strict=True):
            seat.update(
                hole=list(player["hole"]), mode=player["mode"], style=player["style"]
            )
    return dict(
        index=index,
        steps=steps,
        game=projected,
        caption=caption,
        odds=price,
        advice=advice,
        net=projected["seats"][0]["chips"] - hand["players"][0]["start"],
    )
