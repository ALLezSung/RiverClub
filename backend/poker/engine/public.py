"""Information available at the table. Only a settled, public hand may be ranked here."""

from functools import lru_cache

from pokerkit import StandardHighHand

BOARD_LENGTH = (0, 3, 4, 5)


@lru_cache(maxsize=128)
def best_five(hole, board):
    hand = StandardHighHand.from_game(hole, board)
    return tuple(c.rank.value + c.suit.value for c in hand.cards)


def best_cards(seat, board):
    return list(best_five("".join(seat.hole), "".join(board)))


def pot_amounts(seats):
    """Include wagers exactly once. Only all-in thresholds create side pots."""
    amounts = [s.paid for s in seats]
    thresholds = {s.paid for s in seats if s.hole and not s.folded and not s.chips}
    result = []
    last = 0
    for level in sorted(thresholds | {max(amounts)}):
        if level > last:
            # A partial wager below the next threshold (including the small
            # blind and folded chips) still belongs to this layer.
            result.append(sum(max(0, min(a, level) - last) for a in amounts))
            last = level
    return result


def table_view(g, reveal=None):
    v = g.view()
    v["show"] = g.show
    v["best"] = {}
    v["runout"] = reveal is not None
    if reveal is not None:
        # The rules engine has already run the board. Rewind *all* result
        # fields, including the winner's stack, elimination marks and side pots.
        v.update(
            board=v["board"][: BOARD_LENGTH[reveal]],
            street=reveal,
            done=False,
            over=False,
            actor=None,
            top=0,
            nbet=0,
            legal={},
            pots=[dict(amount=p["amount"], winners=[]) for p in g.pots],
        )
        for s in v["seats"]:
            s.update(chips=s["chips"] - s["won"], won=0, bet=0, label="")
            if s["playing"]:
                s["rank"] = 0
    elif g.done and g.show:
        for i, s in enumerate(g.seats):
            if s.won:
                cards = best_cards(s, g.board)
                v["best"][str(i)] = cards
                if s.label == "同花顺" and {c[0] for c in cards} == set("TJQKA"):
                    v["seats"][i]["label"] = "皇家同花顺"
    elif not g.done:
        v["pots"] = [dict(amount=p, winners=[]) for p in pot_amounts(g.seats)]
    return v
