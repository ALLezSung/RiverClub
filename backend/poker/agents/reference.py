"""Local replay analysis. Accept exactly an ordinary live decision view."""

from random import Random

from ..engine import DECK
from .local import score
from .price import contested
from .registry import current


def open_share(view, trials=192):
    """Expected share against unknown opponents. Ignore unmatched side pots."""
    me = view["seats"][0]
    if me["folded"] or not me["playing"]:
        return None
    board = view["board"]
    known = set(board + me["hole"])
    pool = [card for card in DECK if card not in known]
    seats = view["seats"]
    live = [i for i, s in enumerate(seats) if s["playing"] and not s["folded"]]
    if len(live) < 2:
        return None
    layers = contested(view, 0, live)
    rng = Random(2702)
    win = 0
    for _ in range(trials):
        sample = rng.sample(pool, (len(live) - 1) * 2 + 5 - len(board))
        final = board + sample[2 * (len(live) - 1) :]
        ranks = {0: score(final + me["hole"])}
        for k, i in enumerate(live[1:]):
            ranks[i] = score(final + sample[2 * k : 2 * k + 2])
        for amount, who in layers:
            values = [ranks[i] for i in who]
            if ranks[0] == max(values):
                win += amount / values.count(ranks[0])
    return win / (sum(a for a, _ in layers) * trials) if layers else None


def reference(view):
    if view["done"] or view.get("show", False):
        return None
    policy = current()
    if view["actor"] != 0:
        return dict(equity=open_share(view), option=None)
    if policy.distribution is not None:
        options, estimate = policy.distribution(view, "hard", 2702, review=True)
        # Give an illustrative high-weight line, never a verdict on the play.
        move, target = max(options, key=options.get)
        equity = estimate.share
    else:
        move, target = policy.choose(view, "hard", 2702)
        equity = open_share(view)
    return dict(equity=equity, option=dict(move=move, target=target))
