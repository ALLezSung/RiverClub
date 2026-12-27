"""Matched risk and eligible rewards calculated from visible contributions only."""

from ..engine.settlement import pot_layers


def matched_call(paid, actor, call):
    """Return chips at risk and immediate odds for one projected call.

    A nominal big blind can exceed every live stack. When no further chips are
    put in behind us, the excess above the next contribution is ours already.
    """
    if not call:
        return 0, 0.0
    old = paid[actor]
    limit = min(old + call, max(p for j, p in enumerate(paid) if j != actor))
    risk = limit - old
    if risk <= 0:
        return 0, 0.0
    return risk, risk / (risk + sum(min(p, limit) for p in paid))


def matched_price(v):
    """Include dead money, never inaccessible layers or an uncalled refund."""
    paid = [s["paid"] for s in v["seats"]]
    return matched_call(paid, v["actor"], v["legal"]["call"])[1]


def forecast(view, actor, continuing):
    """One possible continuation to showdown at the current call amount.

    'continuing' includes the caller. Others retain their committed chips
    but forfeit eligibility. No chip above the caller's capacity can be won.
    Return the covered part of the call and all pots it can win together.
    """
    seats = view["seats"]
    me = seats[actor]
    limit = me["paid"] + min(me["chips"], max(0, view["top"] - me["bet"]))
    paid = [
        min(s["paid"] + (s["chips"] if i in continuing else 0), limit)
        for i, s in enumerate(seats)
    ]
    cap = sorted(paid)[-2]
    layers = pot_layers([min(p, cap) for p in paid], continuing)
    return max(0, cap - me["paid"]), [
        (amount, who) for amount, who in layers if actor in who
    ]


def contested(view, actor, live):
    return forecast(view, actor, live)[1]
