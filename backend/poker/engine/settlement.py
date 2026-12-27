"""Settle a completed hand once. No turn management or persistence here."""

from pokerkit import StandardHighHand

LABELS = dict(
    zip(
        [
            "High card",
            "One pair",
            "Two pair",
            "Three of a kind",
            "Straight",
            "Flush",
            "Full house",
            "Four of a kind",
            "Straight flush",
        ],
        ["高牌", "一对", "两对", "三条", "顺子", "同花", "葫芦", "四条", "同花顺"],
    )
)


def _layers(seats, live, order):
    """Remove the uncalled excess and group matched chips by eligibility."""
    first, second = sorted(seats, key=lambda s: s.paid, reverse=True)[:2]
    refund = first.paid - second.paid
    first.chips += refund
    first.paid -= refund
    first.bet = max(0, first.bet - refund)
    return pot_layers([s.paid for s in seats], [i for i in order if i in live])


def pot_layers(paid, contenders):
    """Split matched contributions. Preserve contender order for odd chips."""
    return [[amount, who] for _, amount, who in layer_details(paid, contenders)]


def layer_details(paid, contenders):
    """Keep the cumulative threshold alongside each layer for chip movements."""
    last = 0
    layers = []
    for level in sorted(set(paid) - {0}):
        amount = (level - last) * sum(p >= level for p in paid)
        eligible = [i for i in contenders if paid[i] >= level]
        if not eligible:
            raise ValueError("没有可领取底池的席位")
        if layers and layers[-1][2] == eligible:
            layers[-1][0] = level
            layers[-1][1] += amount
        else:
            layers.append([level, amount, eligible])
        last = level
    return layers


def settle(seats, live, order, board):
    hands = {}
    if len(live) > 1:
        for i in live:
            h = StandardHighHand.from_game("".join(seats[i].hole), "".join(board))
            hands[i] = h
            seats[i].label = LABELS.get(h.entry.label.value, h.entry.label.value)
    pots = []
    for amount, eligible in _layers(seats, live, order):
        if hands:
            best = max(hands[i] for i in eligible)
            winners = [i for i in eligible if hands[i] == best]
        else:
            winners = eligible
        pots.append(dict(amount=amount, winners=winners))
        share, odd = divmod(amount, len(winners))
        for j, i in enumerate(winners):
            gain = share + int(j < odd)
            seats[i].won += gain
            seats[i].chips += gain

    # A busted seat committed its entire starting stack. Equal stacks
    # busting together share the same place, regardless of seat number.
    busted = [s for s in seats if not s.rank and not s.chips]
    survivors = sum(s.chips > 0 for s in seats)
    for s in busted:
        s.rank = survivors + 1 + sum(t.paid > s.paid for t in busted)
    return pots
