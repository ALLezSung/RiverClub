"""Checks shared by tournament snapshots and single-hand replays."""


def validate_blinds(g):
    """Check positions before the deal, while rank zero means playing this hand."""
    n = len(g.seats)
    if not (all(type(i) is int for i in (g.dealer, g.sb, g.bb)) and 0 <= g.dealer < n):
        raise ValueError("庄位或盲注位置无效")
    playing = [i for i in g.order(g.dealer) if not g.seats[i].rank]
    if len(playing) < 2 or (g.hand == 0 and len(playing) != n):
        raise ValueError("参与本手的席位无效")
    if len(playing) == 2:
        valid = g.dealer == g.sb == playing[-1] and g.bb == playing[0]
    elif g.sb == -1:
        # A missing small blind requires an empty seat between button and BB.
        valid = g.bb == playing[0] and g.bb != (g.dealer + 1) % n
    else:
        valid = [g.sb, g.bb] == playing[:2]
    if not valid:
        raise ValueError("庄位与盲注位置不一致")


def validate_events(events, n):
    # An all-in blind also uses "All in". Its position in this list matters.
    if not isinstance(events, list) or not 1 <= len(events) <= 256:
        raise ValueError("行动记录长度无效")
    for event in events:
        if not isinstance(event, list) or len(event) != 4:
            raise ValueError("行动记录格式无效")
        street, actor, name, total = event
        if not (
            all(type(k) is int for k in (street, actor, total))
            and 0 <= street <= 3
            and 0 <= actor < n
            and isinstance(name, str)
            and total >= 0
        ):
            raise ValueError("行动记录字段无效")


def apply_event(g, event):
    """Reapply one voluntary action and match its canonical label and amount."""
    street, who, name, total = event
    if g.done or g.actor != who or g.street != street:
        raise ValueError("行动顺序不一致")
    g.act("raise" if name in ("Bet", "Raise") else name.lower().replace(" ", ""), total)
    if g.events[-1] != event:
        raise ValueError("行动与规则不一致")


def valid_pots(pots):
    # True and 1 compare equal in Python. Check numeric types before equality.
    return isinstance(pots, list) and all(
        isinstance(pot, dict)
        and type(pot.get("amount")) is int
        and isinstance(pot.get("winners"), list)
        and all(type(i) is int for i in pot["winners"])
        for pot in pots
    )
