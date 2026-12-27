"""Validate a snapshot by replaying the current hand. Never import arbitrary attributes."""

from copy import deepcopy

from .history import apply_event, valid_pots, validate_blinds, validate_events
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
    state["settings"] = cfg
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
    validate_blinds(g)
    playing = len(g.alive())
    _require(all(s.hole or s.rank > playing for s in seats))
    _require(sum(s.chips for s in seats) == n * cfg["stack"])
    g._deal(_deck_before_deal(state, seats, g.order(g.dealer)))
    events = state["events"]
    validate_events(events, n)
    _require(events[: len(g.events)] == g.events)
    _require(valid_pots(state["pots"]))
    for event in events[len(g.events) :]:
        apply_event(g, event)
    g.validate()
    if legacy:
        _normalize_v1(g, state)
    _require(g.snapshot() == state)
    return g


def _normalize_v1(g, state):
    # Only a short opening bet used to be omitted. A short all-in call
    # after a full opening bet cannot explain a missing slot.
    if state["nbet"] == g.nbet - 1 and g.street > 0:
        opening = next(
            (total for st, _, _, total in g.events if st == g.street and total > 0),
            0,
        )
        if 0 < opening < g.big:
            state["nbet"] = g.nbet
    if g.done:
        # An old seat-order tie break occupied consecutive places. Never
        # normalize a wrong rank from another stack or a previous hand.
        places = {}
        for seat, row in zip(g.seats, state["seats"], strict=True):
            if seat.hole and seat.rank:
                places.setdefault(seat.rank, []).append(row)
        for rank, rows in places.items():
            actual = sorted(row["rank"] for row in rows)
            if actual == list(range(rank, rank + len(rows))):
                for row in rows:
                    row["rank"] = rank
