"""The portable, deliberately small hand format, separate from game saves."""

from math import isfinite

from ..engine import DECK
from ..engine.positions import hand_code

RULES = 2


def capture(g):
    if not g.done:
        raise ValueError("本手还未结算")
    return dict(
        rules=RULES,
        hand=g.hand,
        small=g.small,
        big=g.big,
        dealer=g.dealer,
        sb=g.sb,
        bb=g.bb,
        players=[
            dict(
                name=s.name,
                start=s.chips + s.paid - s.won,
                hole=list(s.hole),
                mode=s.mode.split(":")[0],
                style=g.settings["styles"][i - 1] if i else "",
            )
            for i, s in enumerate(g.seats)
        ],
        board=list(g.board),
        events=[list(e) for e in g.events],
        result=dict(
            won=[s.won for s in g.seats],
            net=[s.won - s.paid for s in g.seats],
            show=g.show,
            pots=[
                dict(amount=p["amount"], winners=p["winners"].copy()) for p in g.pots
            ],
        ),
    )


def summary(hand):
    players = hand["players"]
    return dict(
        holes=players[0]["hole"],
        board=hand["board"],
        number=hand["hand"],
        size=sum(bool(p["hole"]) for p in players),
        net=hand["result"]["net"][0] / hand["big"],
        big=hand["big"],
    )


def preview(info):
    """The history page receives only the public thumbnail, even on old rows."""
    holes, board = info["holes"], info["board"]
    if not (
        isinstance(holes, list)
        and len(holes) in (0, 2)
        and isinstance(board, list)
        and len(board) in (0, 3, 4, 5)
        and set(holes + board) <= set(DECK)
        and len(set(holes + board)) == len(holes) + len(board)
        and type(info["size"]) is int
        and 2 <= info["size"] <= 8
        and all(type(info[k]) is int and info[k] > 0 for k in ("number", "big"))
        and type(info["net"]) in (float, int)
        and isfinite(info["net"])
    ):
        raise ValueError("收藏摘要损坏")
    return {k: info[k] for k in ("holes", "board", "number", "size", "net", "big")}


def title(info):
    code = hand_code(info["holes"]) if info["holes"] else "观战"
    return (
        f"{code} · {info['size']} 人桌 · 第 {info['number']} 手 · {info['net']:+.2f} BB"
    )
