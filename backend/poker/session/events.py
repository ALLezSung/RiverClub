"""Ephemeral public cues. The engine never executes commands from an animation."""

from dataclasses import dataclass

from ..engine.public import table_view
from ..engine.settlement import layer_details


@dataclass(frozen=True)
class Before:
    pot: int
    call: int
    bets: tuple
    street: int
    carried: tuple = ()

    @classmethod
    def capture(cls, g):
        return cls(
            sum(s.paid for s in g.seats),
            g.legal()["call"],
            tuple(s.bet for s in g.seats),
            g.street,
            tuple(s.paid - s.bet for s in g.seats),
        )


def collection(g, committed, carried):
    """Move only matched chips added *this street* into the correct pool.

    Prior-street chips already sit on the table. The final engine contributions
    exclude refunds even when a runout reset the street wagers to zero.
    """
    paid = [s.paid for s in g.seats]
    contenders = [i for i, s in enumerate(g.seats) if s.hole and not s.folded]
    bets = [p - prev for p, prev in zip(paid, carried, strict=True)]
    refunds = [bet - kept for bet, kept in zip(committed, bets, strict=True)]
    transfers = []
    low = 0
    for index, (high, _, _) in enumerate(layer_details(paid, contenders)):
        for i, total in enumerate(paid):
            amount = min(total, high) - max(carried[i], low)
            if amount > 0:
                transfers.append(dict(seat=i, pool=index, amount=amount))
        low = high
    return dict(kind="collect", bets=bets, refunds=refunds, transfers=transfers)


def opening(g):
    cues = [
        dict(
            kind="deal",
            dealer=g.dealer,
            order=[i for i in g.order(g.dealer) if g.seats[i].hole],
            blinds=[e.copy() for e in g.events[: 1 + int(g.sb >= 0)]],
            level_up=bool(
                g.hand > 1
                and g.settings["interval"]
                and not (g.hand - 1) % g.settings["interval"]
            ),
        )
    ]
    if g.done:
        blinds = [0] * len(g.seats)
        for _, i, _, amount in cues[0]["blinds"]:
            blinds[i] = amount
        cues.append(collection(g, blinds, [0] * len(blinds)))
    return cues


def action_cues(g, before):
    street, i, action, total = g.events[-1]
    paid = total - before.bets[i]
    large = action == "Raise" and paid - before.call >= before.pot + before.call
    cues = [dict(kind="act", seat=i, move=action, amount=paid, large=large)]
    if g.street > before.street or g.done:
        bets = list(before.bets)
        bets[i] = total
        cues.append(collection(g, bets, before.carried or [0] * len(bets)))
    if not g.done and g.street > before.street:
        cues.append(dict(kind="street", street=g.street))
    return cues


def settlement(g, already_open=False):
    cues = []
    if g.show and not already_open:
        cues.append({"kind": "open"})
    v = table_view(g)
    for j, p in enumerate(g.pots):
        share, odd = divmod(p["amount"], len(p["winners"]))
        awards = [
            dict(seat=i, amount=share + int(k < odd), label=v["seats"][i]["label"])
            for k, i in enumerate(p["winners"])
        ]
        cues.append(dict(kind="award", pool=j, awards=awards))
    out = [i for i, s in enumerate(g.seats) if s.rank and s.hole]
    if out:
        cues.append(dict(kind="out", seats=out))
    if len(g.alive()) == 2 and out:
        cues.append(dict(kind="duel"))
    if len(g.alive()) == 1:
        cues.append(dict(kind="champion", seat=g.alive()[0]))
    return cues
