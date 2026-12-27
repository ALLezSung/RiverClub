"""Pure betting rights, shared by the engine and public hand analysis."""

from .settings import BET_CAP


def legal_actions(chips, bet, faced, top, increment, big, nbet, active):
    cost = max(0, top - bet)
    maximum = bet + chips
    minimum = top + increment if top else big
    right = faced < 0 or top - faced >= increment
    can_raise = right and nbet < BET_CAP and maximum > top and active > 1
    return dict(
        call=min(cost, chips),
        check=not cost,
        fold=bool(cost),
        minimum=minimum if can_raise and maximum >= minimum else None,
        maximum=maximum,
        allin=can_raise or chips <= cost,
    )


def raised(top, increment, nbet, target):
    """A short opening bet takes slot one. A short raise uses no extra slot."""
    delta = target - top
    return target, max(increment, delta), nbet + int(delta >= increment or top == 0)
