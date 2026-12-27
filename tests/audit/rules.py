"""Independent ledger checks for River Club. Run from the repository root.

Each seed generates a 2-to-8-player tournament with fixed or increasing
blinds. The ledger tracks a pending-player set and previous targets, builds
the full-raise history, and settles by live commitment thresholds. It ranks
seven-card hands by enumerating all 21 five-card subsets without PokerKit.
The tested engine supplies the initial button, blind levels and deck format.
Action choices are synthetic, deliberately oversampling edge cases. This
does not test bot quality, user data, presentation, or network endpoints.

The 80-hand limit is reported separately from finished tournaments. Counts for ties
and odd chips refer to pots. "cap" and "no_reopen" count decision points.
"""

import json
from collections import Counter, defaultdict
from itertools import combinations
from random import Random

from backend.poker.analysis.archive import capture
from backend.poker.engine import DECK, Game
from backend.poker.engine.line import decisions
from backend.poker.engine.public import best_cards, table_view
from backend.poker.engine.replay import apply_event, start_hand, validate_result

LABELS = ["高牌", "一对", "两对", "三条", "顺子", "同花", "葫芦", "四条", "同花顺"]


def five(cards):
    values = sorted(("  23456789TJQKA".index(c[0]) for c in cards), reverse=True)
    same = all(c[-1] == cards[0][-1] for c in cards)
    if values == [14, 5, 4, 3, 2]:
        values = [5, 4, 3, 2, 1]
    if values == list(range(values[0], values[0] - 5, -1)):
        return (8 if same else 4, values[0])
    if same:
        return (5, *values)
    groups = sorted(((values.count(v), v) for v in set(values)), reverse=True)
    cat = {
        (1, 1, 1, 1, 1): 0,
        (2, 1, 1, 1): 1,
        (2, 2, 1): 2,
        (3, 1, 1): 3,
        (3, 2): 6,
        (4, 1): 7,
    }[tuple(k for k, v in groups)]
    return (cat, *(v for k, v in groups))


def best(cards):
    return max(map(five, combinations(cards, 5)))


def seating(n, old, live):
    _, prior_sb, prior_bb = old
    next_bb = next(i for i in ring(n, prior_bb) if i in live)
    if len(live) == 2:
        other = next(i for i in live if i != next_bb)
        return other, other, next_bb
    return (
        prior_sb if prior_sb >= 0 else (prior_bb - 1) % n,
        prior_bb if prior_bb in live else -1,
        next_bb,
    )


def ring(n, after):
    return [*range(after + 1, n), *range(after + 1)]


def award(game, opening, contrib, live, board, counters):
    # Folded stacks contribute chips but never introduce a new side pot.
    cap = sorted(contrib)[-2]
    pay = [min(cap, c) for c in contrib]
    if pay != contrib:
        counters["refund"] += 1
    assert [s.paid for s in game.seats] == pay
    winners = defaultdict(int)
    expected = []
    low = 0
    ranks = {}
    if len(live) > 1:
        assert game.show and len(board) == 5
        for i in live:
            cards = game.seats[i].hole + board
            ranks[i] = best(cards)
            hand = best_cards(game.seats[i], board)
            assert (
                len(hand) == len(set(hand)) == 5
                and set(hand) <= set(cards)
                and five(hand) == ranks[i]
            )
            assert game.seats[i].label == LABELS[ranks[i][0]]
            counters[game.seats[i].label] += 1
    else:
        assert not game.show
    for high in sorted({pay[i] for i in live}):
        amount = sum(max(0, min(p, high) - low) for p in pay)
        low = high
        if not amount:
            continue
        eligible = [
            i for i in ring(len(pay), game.dealer) if i in live and pay[i] >= high
        ]
        who = (
            eligible
            if not ranks
            else [i for i in eligible if all(ranks[i] >= ranks[j] for j in eligible)]
        )
        expected.append({"amount": amount, "winners": who})
        if amount % len(who):
            counters["odd"] += 1
        if len(who) > 1:
            counters["tie"] += 1
        for j, i in enumerate(who):
            winners[i] += (amount + len(who) - 1 - j) // len(who)
    assert game.pots == expected, (game.pots, expected)
    if len(game.pots) > 1:
        counters["side"] += 1
    assert sum(pay) == sum(winners.values())
    assert [s.won for s in game.seats] == [winners[i] for i in range(len(opening))]
    final = [s - p + winners[i] for i, (s, p) in enumerate(zip(opening, pay))]
    assert [s.chips for s in game.seats] == final
    for i, start in enumerate(opening):
        if start and not final[i]:
            place = 1 + sum(f > 0 or s > start for f, s in zip(final, opening))
            assert game.seats[i].rank == place
    return final


def choose(rng, legal, depth):
    moves = (
        ["check"] * 4
        if legal["check"]
        else ["call"] * 4 + ["fold"] * (3 if depth % 4 else 1)
    )
    if legal["allin"]:
        moves += ["allin"] * (1 if legal["minimum"] else 3)
    if legal["minimum"]:
        moves += ["raise"] * (6 if depth % 3 == 0 else 2)
    move = rng.choice(moves)
    lo = legal["minimum"] or 0
    hi = legal["maximum"]
    return move, (
        rng.choice((lo, lo, min(lo + 1, hi), hi, rng.randint(lo, hi)))
        if move == "raise"
        else 0
    )


def hand(g, stacks, rng, counters):
    n = len(stacks)
    live = {i for i, v in enumerate(stacks) if v}
    if g.sb < 0:
        counters["dead_sb"] += 1
    if g.dealer not in live:
        counters["dead_dealer"] += 1
    if len(live) == 2:
        counters["hu"] += 1
    chips = stacks.copy()
    spent = [0] * n
    order = ring(n, g.dealer)
    shoe = DECK.copy()
    Random(f"{g.seed}-{g.hand}").shuffle(shoe)
    for j in range(2):
        for i in order:
            if i in live:
                assert g.seats[i].hole[j] == shoe.pop()
    trace = []
    board = []
    events = []
    for st in range(4):
        if st and len(live) > 1:
            shoe.pop()
            board.extend(shoe.pop() for _ in range(3 if st == 1 else 1))
        if len(live) == 1:
            break
        bets = [0] * n
        acts = {}
        fulls = []
        opening = g.big
        attacked = st == 0
        if not st:
            for i, blind, label in ((g.sb, g.small, "SB"), (g.bb, g.big, "BB")):
                if i < 0:
                    continue
                posted = min(chips[i], blind)
                if posted < blind:
                    counters["short_" + label] += 1
                bets[i] = posted
                chips[i] -= posted
                spent[i] += posted
                events.append([0, i, label if chips[i] else "All in", posted])
        cursor = g.bb if not st else g.dealer
        pending = {i for i in live if chips[i]}
        while len(live) > 1:
            active = {i for i in live if chips[i]}
            if not active:
                break
            current = max(bets[i] for i in live)
            if not st and len(active) > 1:
                current = max(current, g.big)
            if len(active) == 1:
                only = next(iter(active))
                if bets[only] >= current:
                    break
            queue = [i for i in ring(n, cursor) if i in pending and i in active]
            if not queue:
                break
            i = queue[0]
            pending.discard(i)
            cursor = i
            increment = max([opening] + fulls)
            nbet = len(fulls) + int(not st or attacked)
            reopen = i not in acts or current >= acts[i] + increment
            if i in acts and current > acts[i] and current < acts[i] + increment:
                counters["no_reopen"] += 1
            if nbet == 5:
                counters["cap"] += 1
            cost = current - bets[i]
            maximum = chips[i] + bets[i]
            entitled = len(active) >= 2 and nbet < 5 and reopen
            legal = {
                "call": min(chips[i], cost),
                "check": cost == 0,
                "fold": cost != 0,
                "minimum": current + increment
                if entitled and maximum >= current + increment
                else None,
                "maximum": maximum,
                "allin": maximum <= current or entitled,
            }
            assert (
                not g.done and g.actor == i and g.street == st and g.board == board
            ), (g.actor, i, g.street, st)
            assert g.nbet == nbet and g.top == current and g.inc == increment, (
                g.nbet,
                nbet,
                g.top,
                current,
                g.inc,
                increment,
            )
            assert g.legal() == legal, (g.legal(), legal)
            assert g.events == events
            assert (
                [s.chips for s in g.seats] == chips
                and [s.paid for s in g.seats] == spent
                and [s.bet for s in g.seats] == bets
            )
            assert sum(spent) + sum(chips) == sum(stacks)
            assert sum(p["amount"] for p in table_view(g)["pots"]) == sum(spent)
            trace.append((i, st, legal, nbet, increment, current, sum(spent)))
            if rng.randrange(7) == 0:
                counters["snapshot"] += 1
                state = json.loads(json.dumps(g.snapshot()))
                assert Game.restore(state).snapshot() == state
            move, target = choose(rng, legal, g.seed)
            if move == "fold":
                live.remove(i)
                label = "Fold"
            else:
                if move == "allin":
                    target = maximum
                elif move != "raise":
                    target = min(maximum, current)
                delta = target - bets[i]
                chips[i] -= delta
                spent[i] += delta
                bets[i] = target
                label = (
                    "All in"
                    if not chips[i]
                    else ("Raise" if current else "Bet")
                    if target > current
                    else ("Check" if delta == 0 else "Call")
                )
                if target > current:
                    if attacked and target - current >= increment:
                        fulls.append(target - current)
                    elif not attacked:
                        opening = max(g.big, target)
                        attacked = True
                    if target - current < increment:
                        counters["short_attack"] += 1
                    pending = active - {i}
                acts[i] = target
            events.append([st, i, label, bets[i]])
            g.act(move, target)
            counters["action"] += 1
    assert g.done and g.events == events
    assert g.board == board
    assert g.deck == shoe
    assert len([1 for i in g.seats if i.hole]) == sum(bool(i) for i in stacks)
    final = award(g, stacks, spent, live, board, counters)
    restored = Game.restore(g.snapshot())
    counters["snapshot"] += 1
    assert restored.snapshot() == g.snapshot()
    public = list(decisions(stacks, g.events, g.sb, g.big))
    assert [
        (d.actor, d.street, d.legal, d.number, d.increment, d.top, d.pot)
        for d in public
    ] == trace
    record = capture(g)
    game = start_hand(record)
    for event in events[len(game.events) :]:
        apply_event(game, event)
    validate_result(game, record)
    assert [s.chips for s in game.seats] == final
    counters["hand"] += 1
    return final


def simulate(seed, counters):
    rng = Random(seed)
    n = seed % 7 + 2
    small = rng.choice([1, 2, 3, 100, 999999])
    stack = rng.choice(
        [
            small * 2,
            small * 2 + 1,
            small * 5,
            small * 20,
            small * 100,
            10**8,
            rng.randint(small * 2, small * 50),
        ]
    )
    game = Game(
        {
            "small": small,
            "stack": stack,
            "interval": rng.choice([0, 1, 2, 10, 20]),
            "bots": ["normal"] * (n - 1),
        },
        seed,
    )
    stacks = [stack] * n
    for _ in range(80):
        stacks = hand(game, stacks, rng, counters)
        live = {i for i, s in enumerate(stacks) if s}
        if len(live) == 1:
            counters["tournament"] += 1
            break
        nextpos = seating(n, (game.dealer, game.sb, game.bb), live)
        game.start()
        assert (game.dealer, game.sb, game.bb) == nextpos


def audit(seeds=10000):
    counters = Counter()
    for seed in range(seeds):
        try:
            simulate(seed, counters)
        except Exception as exc:
            exc.add_note("Rules ledger, seed " + str(seed))
            raise
    return {"seeds": seeds, "unfinished": seeds - counters["tournament"], **counters}
