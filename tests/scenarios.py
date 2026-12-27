"""Legal, deterministic, local-only games for display stress tests."""

from backend.poker.engine import DECK, Game


def royal_table(n=8):
    """Hero acts first with n-1 pots available. Calling down splits each exactly."""
    g = Game(
        dict(small=100, stack=100_000_000, interval=20, bots=["normal"] * (n - 1)), 27
    )
    g.hand = 0
    g.dealer = 0 if n == 2 else n - 3
    g.sb, g.bb = n - 2, n - 1
    total = g.settings["stack"] * n
    unit = (total // ((n + 2) * (n - 1) // 2)) // 2 * 2
    stacks = [unit * i for i in range(1, n - 1)]
    largest = (total - sum(stacks)) // 2
    for seat, start in zip(g.seats, [largest, *stacks, largest], strict=True):
        seat.chips = start
    # Controlled order belongs only to this fixture. Match the engine's
    # two round hole deal and one burn card before each public street.
    deck = DECK.copy()
    from random import Random

    Random(85 + n).shuffle(deck)
    for offset, rank in zip((2, 3, 4, 6, 8), "TJQKA", strict=True):
        source = deck.index(rank + "h")
        dest = -(2 * n + offset)
        deck[source], deck[dest] = deck[dest], deck[source]
    g._deal(deck)
    assert g.actor == 0
    return g
