"""Validate a snapshot by replaying the current hand. Never import arbitrary attributes."""

from copy import deepcopy

from .settings import checked_settings


def _require(condition):
    if not condition:
        raise ValueError("无效存档或牌局状态")


def _deck_before_deal(state, seats, order):
    # Reverse the initial two passes, then each burn and board. The undrawn
    # portion stays untouched, including when loading a previous build.
    dealt = [seats[i].hole[k] for k in range(2) for i in order if seats[i].hole]
    board = state["board"]
    for i, card in enumerate(state["burn"]):
        dealt.append(card)
        dealt.extend(board[:3] if i == 0 else board[i + 2 : i + 3])
    return state["deck"] + dealt[::-1]


def restore_hand(game_cls, seat_cls, payload, legacy=False):
    try:
        return _replay(game_cls, seat_cls, deepcopy(payload), legacy)
    except (
        KeyError,
        TypeError,
        IndexError,
        ValueError,
        AttributeError,
        OverflowError,
    ) as exc:
        raise ValueError("存档与牌局规则不一致") from exc


def _replay(game_cls, seat_cls, state, legacy):
    cfg = checked_settings(state["settings"])
    _require(
        all(
            type(state[k]) is int
            for k in (
                "seed",
                "hand",
                "dealer",
                "sb",
                "bb",
                "street",
                "level",
                "nbet",
                "top",
                "inc",
                "small",
                "big",
            )
        )
    )
    _require(
        1 <= state["hand"]
        and type(state["done"]) is bool
        and type(state["show"]) is bool
    )
    _require(type(state["actor"]) is int or state["actor"] is None)
    seats = [seat_cls(**row) for row in state["seats"]]
    n = len(seats)
    _require(n == len(cfg["bots"]) + 1 and 0 <= state["dealer"] < n)
    for i, s in enumerate(seats):
        _require(type(s.hole) is list and len(s.hole) in (0, 2))
        _require(
            all(
                type(a) is int for a in (s.chips, s.bet, s.paid, s.faced, s.rank, s.won)
            )
        )
        _require(0 <= s.rank <= n and type(s.folded) is bool)
        _require(
            isinstance(s.name, str)
            and s.mode == ("human" if i == 0 else cfg["bots"][i - 1])
        )
        _require(bool(s.hole) or (s.rank >= 2 and s.chips == 0))
        if s.hole:
            s.chips += s.paid - s.won
            s.rank = 0
            _require(s.chips > 0)
    g = game_cls.__new__(game_cls)
    g.settings = cfg
    g.seed = state["seed"]
    g.seats = seats
    g.hand = state["hand"] - 1
    g.dealer, g.sb, g.bb = state["dealer"], state["sb"], state["bb"]
    order = g.order(g.dealer)
    playing = [i for i in order if seats[i].hole]
    _require(all(s.hole or s.rank > len(playing) for s in seats))
    _require(len(playing) >= 2 and sum(s.chips for s in seats) == n * cfg["stack"])
    if len(playing) == 2:
        _require(g.dealer == g.sb == playing[-1] and g.bb == playing[0])
    elif g.sb == -1:
        _require(g.bb == playing[0])
    else:
        _require([g.sb, g.bb] == playing[:2])
    g._deal(_deck_before_deal(state, seats, order))
    events = state["events"]
    _require(
        type(events) is list
        and len(events) <= 256
        and events[: len(g.events)] == g.events
    )
    for street, actor, action, total in events:
        _require(
            all(type(k) is int for k in (street, actor, total)) and type(action) is str
        )
    for pot in state["pots"]:
        _require(
            type(pot["amount"]) is int and all(type(i) is int for i in pot["winners"])
        )
    for event in events[len(g.events) :]:
        street, actor, action, total = event
        _require(
            not g.done
            and g.actor == actor
            and street == g.street
            and type(total) is int
        )
        g.act(
            "raise" if action in ("Bet", "Raise") else action.lower().replace(" ", ""),
            total,
        )
        _require(g.events[-1] == event)
    g.validate()
    if legacy:
        # v1 omitted short opening bets from the cap and broke simultaneous
        # equal-stack ties by seat. Only normalize those two derived fields.
        if (
            state["nbet"] == g.nbet - 1
            and g.street > 0
            and any(
                st == g.street and act == "All in" and 0 < total < g.big
                for st, _, act, total in events
            )
        ):
            state["nbet"] = g.nbet
        for s, row in zip(g.seats, state["seats"]):
            if g.done and s.hole and s.rank and row["rank"] >= 2:
                row["rank"] = s.rank
    _require(g.snapshot() == state)
    return g
