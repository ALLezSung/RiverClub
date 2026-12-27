"""Check both rollout evaluators against the actual showdown ordering.

Enumerate every five-card set. For six and seven cards both implementations
use exactly two pieces of information: rank counts and, if any suit has five
cards, the ranks of that suit. Two simultaneous flush suits require ten cards.
Enumerate these equivalence classes and account for the size of each one.
"""

from collections import Counter
from itertools import combinations, combinations_with_replacement
from math import comb, prod

from pokerkit import Card, StandardHighHand

from backend.poker.agents.local import score as legacy
from backend.poker.agents.v2.ranks import ALL, CARDS, CATEGORY, score


def classes(n):
    for ranks in combinations_with_replacement(range(13), n):
        counts = Counter(ranks)
        if max(counts.values()) > 4:
            continue
        remaining = prod(comb(4, k) for k in counts.values())
        for size in range(5, len(counts) + 1):
            for flush in combinations(counts, size):
                # Choose the flush suit. In every rank, the remaining cards
                # have three possible suits, each of which can appear once.
                multiplicity = 4
                cards = list(flush)
                for rank, count in counts.items():
                    nonflush = count - int(rank in flush)
                    multiplicity *= comb(3, nonflush)
                    cards.extend(rank + 13 * s for s in range(1, nonflush + 1))
                remaining -= multiplicity
                yield tuple(sorted(cards)), multiplicity
        # Assign the sorted rank list cyclically. Copies of a rank are
        # consecutive and no suit can occur five times in this representative.
        assert remaining > 0
        yield (
            tuple(sorted(rank + 13 * (i % 4) for i, rank in enumerate(ranks))),
            remaining,
        )


def audit():
    cards = tuple(Card.parse("".join(CARDS)))
    index = {}
    by_strength = {}
    categories = Counter()
    for hand in combinations(ALL, 5):
        expected = StandardHighHand.lookup.get_entry(
            tuple(cards[i] for i in hand)
        ).index
        current = score(hand)
        assert index.setdefault(current, expected) == expected
        old = legacy([CARDS[i] for i in hand])
        assert by_strength.setdefault(expected, old) == old
        categories[current // CATEGORY] += 1
    # Distinct fast scores must order exactly as all 7,462 distinct showdown
    # strengths, including every kicker, ace-low straight and board tie.
    assert [index[k] for k in sorted(index)] == list(range(7462))
    assert all(by_strength[k] < by_strength[k + 1] for k in range(7461))
    assert sum(categories.values()) == comb(52, 5)
    result = {
        "strengths": len(index),
        "5": {
            "sets": sum(categories.values()),
            "categories": dict(sorted(categories.items())),
        },
    }
    for n in (6, 7):
        categories = Counter()
        representatives = 0
        for hand, weight in classes(n):
            assert len(set(hand)) == len(hand) == n
            # All five-card scores have already been matched against PokerKit.
            expected = max(index[score(subset)] for subset in combinations(hand, 5))
            current = score(hand)
            assert index[current] == expected and score(hand[::-1]) == current, hand
            assert legacy([CARDS[i] for i in hand]) == by_strength[expected], hand
            categories[current // CATEGORY] += weight
            representatives += 1
        assert sum(categories.values()) == comb(52, n)
        result[str(n)] = dict(
            classes=representatives,
            sets=sum(categories.values()),
            categories=dict(sorted(categories.items())),
        )
    return result
