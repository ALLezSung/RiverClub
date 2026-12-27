"""Rebuild a single hand without a tournament seed or the actual unused deck."""

from . import DECK, Game, Seat
from .history import apply_event, valid_pots, validate_blinds, validate_events
from .settings import LOCAL_MODES, STYLES

__all__ = ("apply_event", "start_hand", "validate_result")


def _seat(player, index):
    hole, start = player["hole"], player["start"]
    if not (
        isinstance(player["name"], str)
        and isinstance(hole, list)
        and len(hole) in (0, 2)
        and type(start) is int
        and start >= 0
        and bool(start) == bool(hole)
        and player["mode"] in ((*LOCAL_MODES, "ai") if index else ("human",))
        and player["style"] in (STYLES if index else ("",))
    ):
        raise ValueError("收藏席位不完整")
    # An eliminated seat remains inert. No actual bot identity enters advice.
    return Seat(
        player["name"],
        "normal" if index else "human",
        start,
        rank=0 if hole else -1,
    )


def start_hand(record):
    try:
        return _start_hand(record)
    except (KeyError, TypeError, IndexError) as exc:
        raise ValueError("收藏牌局格式无效") from exc


def _start_hand(record):
    players = record["players"]
    if not (
        isinstance(players, list)
        and 2 <= len(players) <= 8
        and all(
            type(record[k]) is int and record[k] > 0 for k in ("hand", "big", "small")
        )
        and type(record["result"]["show"]) is bool
    ):
        raise ValueError("收藏牌局信息无效")
    validate_events(record["events"], len(players))
    seats = [_seat(player, i) for i, player in enumerate(players)]
    stack, remainder = divmod(sum(s.chips for s in seats), len(seats))
    if remainder:
        raise ValueError("收藏筹码总额无效")
    g = Game.__new__(Game)
    g.seats = seats
    g.dealer, g.bb, g.sb = record["dealer"], record["bb"], record["sb"]
    g.hand = record["hand"] - 1
    validate_blinds(g)
    g.seed = 0
    g.settings = {
        "small": record["small"],
        "stack": stack,
        "interval": 0,
        "bots": ["normal"] * (len(seats) - 1),
        "styles": ["balanced"] * (len(seats) - 1),
    }
    cards = [
        players[i]["hole"][j]
        for j in range(2)
        for i in g.order(g.dealer)
        if players[i]["hole"]
    ]
    board = record["board"]
    if (
        not isinstance(board, list)
        or len(board) not in (0, 3, 4, 5)
        or not set(cards + board) <= set(DECK)
        or len(cards + board) != len(set(cards + board))
    ):
        raise ValueError("收藏牌面不完整")
    filler = [c for c in DECK if c not in cards and c not in board]
    # Dummy burns serve only to align the known board with the engine's draws.
    for street in (board[:3], board[3:4], board[4:5]):
        if street:
            cards.append(filler.pop())
            cards.extend(street)
    g._deal(filler + cards[::-1])
    if (
        g.events != record["events"][: len(g.events)]
        or g.small != record["small"]
        or g.big != record["big"]
    ):
        raise ValueError("盲注与收藏不一致")
    return g


def validate_result(g, record):
    """Check the archived settlement only when playback reaches the last action."""
    result = record["result"]
    if (
        not g.done
        or g.board != record["board"]
        or g.events != record["events"]
        or g.show is not result["show"]
        or not valid_pots(result.get("pots"))
        or g.pots != result["pots"]
        or [s.won for s in g.seats] != result.get("won")
        or [s.won - s.paid for s in g.seats] != result.get("net")
        or not all(type(v) is int for v in result["won"] + result["net"])
    ):
        raise ValueError("收藏结算与规则不一致")
