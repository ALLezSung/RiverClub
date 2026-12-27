"""Adversarial legal hands and corruption at snapshot / favorite boundaries."""

from copy import deepcopy

import pytest

from backend.poker.analysis.archive import capture
from backend.poker.analysis.review import review
from backend.poker.engine import DECK, Game, InvalidAction
from backend.poker.engine.line import decisions
from backend.poker.engine.public import table_view
from backend.poker.engine.replay import start_hand


def _deal(stacks, small=100, *, river=None):
    """Seat 0 acts first. A rigged board still passes through the real burns."""
    n = len(stacks)
    stack, rem = divmod(sum(stacks), n)
    assert rem == 0
    g = Game(
        {"small": small, "stack": stack, "interval": 0, "bots": ["normal"] * (n - 1)}, 1
    )
    g.hand = 0
    g.dealer = max(0, n - 3)
    g.sb, g.bb = n - 2, n - 1
    for seat, chips in zip(g.seats, stacks, strict=True):
        seat.chips = chips
    deck = DECK.copy()
    if river:
        for pos, card in zip((2, 3, 4, 6, 8), river, strict=True):
            source = deck.index(card)
            target = -(2 * n + pos)
            deck[source], deck[target] = deck[target], deck[source]
    g._deal(deck)
    return g


def _check_down(g):
    while not g.done:
        g.act("check" if g.legal()["check"] else "call")
    return g


def _frame(record, step):
    return review(record, step, advisor=lambda _: None)["game"]


@pytest.mark.parametrize("last,minimum", [(1799, None), (1800, 2600), (1801, 2601)])
def test_cumulative_reopening_is_personal_even_after_save(last, minimum):
    stacks = [3000, 1300, 3000, last, 3000, 7700 - last]
    g = _deal(stacks)
    g.act("raise", 1000)  # Last full increment is 800.
    g.act("allin")  # 1300
    g.act("call")  # Seat 2 has now faced 1300, seat 0 only 1000.
    g.act("allin")
    g.act("fold")
    g.act("fold")
    g = Game.restore(g.snapshot())
    assert (g.actor, g.nbet, g.inc) == (0, 2, 800)
    assert g.legal()["minimum"] == minimum
    assert g.legal()["allin"] == (minimum is not None)
    g.act("call")
    assert g.actor == 2 and g.legal()["call"] == last - 1300
    assert not g.legal()["allin"] and g.legal()["minimum"] is None
    g.act("call")
    first, second = list(decisions(stacks, g.events, g.sb, g.big))[-2:]
    assert first.legal["minimum"] == minimum and not second.may_raise


@pytest.mark.parametrize("chips", [1000, 1001])
def test_heads_up_capped_all_in_is_legal_only_as_a_call(chips):
    g = _deal([chips, chips])
    for target in (400, 600, 800, 1000):
        g.act("raise", target)
    assert g.actor == g.sb == g.dealer and g.nbet == 5
    assert g.legal()["minimum"] is None and g.legal()["call"] == 200
    if chips == 1000:
        assert g.legal()["allin"]
        g.act("allin")
        assert g.done and g.show
    else:
        before = g.snapshot()
        with pytest.raises(InvalidAction):
            g.act("allin")
        assert g.snapshot() == before
        g.act("call")
        assert (g.street, g.actor, g.nbet) == (1, g.bb, 0)


def test_dead_money_odd_chips_and_refund_split_on_one_royal_board():
    g = _deal([5, 12, 8, 11, 16, 8], 1, river=["As", "Ks", "Qs", "Js", "Ts"])
    for move in ("allin", "call", "allin", "allin", "fold", "call", "fold"):
        g.act(move)
    # Seats 1 and 4 fold five chips and one chip. Seat 3 gets three back.
    assert [s.paid for s in g.seats] == [5, 5, 8, 8, 1, 8]
    assert g.pots == [
        {"amount": 26, "winners": [5, 0, 2, 3]},
        {"amount": 9, "winners": [5, 2, 3]},
    ]
    assert [s.won for s in g.seats] == [7, 0, 9, 9, 0, 10]
    assert [s.chips for s in g.seats] == [7, 7, 9, 12, 15, 10]
    assert Game.restore(g.snapshot()).snapshot() == g.snapshot()
    # Seven voluntary actions followed by three board reveals and settlement.
    frame = _frame(capture(g), 11)
    assert frame["done"] and frame["pots"] == g.pots
    assert frame["best"] == table_view(g)["best"]
    assert all(set(cards) == set(g.board) for cards in frame["best"].values())


def test_v1_short_call_is_not_a_short_opening_bet():
    g = _deal([1750, 1000, 1000, 250])
    while g.street == 0:
        g.act("check" if g.legal()["check"] else "call")
    g.act("raise", 200)
    g.act("call")
    assert g.events[-1] == [1, g.bb, "All in", 50]
    state = g.snapshot()
    state["nbet"] = 0
    with pytest.raises(ValueError):
        Game.restore(state, legacy=True)


def test_v1_only_normalizes_consecutive_tied_places():
    g = Game({"small": 100, "stack": 200, "interval": 0, "bots": ["normal"] * 3}, 0)
    _check_down(g)
    state = g.snapshot()
    assert [seat["rank"] for seat in state["seats"]] == [2, 2, 2, 0]
    for i, place in enumerate((4, 2, 3)):
        state["seats"][i]["rank"] = place
    original = deepcopy(state)
    assert Game.restore(state, legacy=True).snapshot() == g.snapshot()
    assert state == original
    state["seats"][0]["rank"] = 3
    with pytest.raises(ValueError):
        Game.restore(state, legacy=True)


def test_missing_small_blind_requires_an_empty_seat():
    g = _deal([1000] * 4)
    for seat in g.seats:
        seat.chips += seat.paid
    g.sb, g.bb = -1, (g.dealer + 1) % 4
    g._deal()
    while not g.done:
        g.act("fold")
    with pytest.raises(ValueError):
        Game.restore(g.snapshot())
    with pytest.raises(ValueError):
        start_hand(capture(g))


@pytest.mark.parametrize(
    ("path", "bad"),
    [
        (("players", 0, "hole"), ["As"]),
        (("players", 0, "start"), 1000.0),
        (("players", 1, "mode"), "ai:private-id"),
        (("players", 1, "style"), "random"),
        (("bb",), 4),
        (("dealer",), 5),
        (("events", 0, 0), False),
        (("events", 2, 1), False),
        (("events", -1, 3), False),
        (("events",), []),
        (("result", "show"), 1),
    ],
)
def test_bad_archive_fields_raise_value_error(path, bad):
    record = capture(_check_down(_deal([1000] * 4)))
    section = record
    for key in path[:-1]:
        section = section[key]
    section[path[-1]] = bad
    with pytest.raises(ValueError):
        _frame(record, 0)


@pytest.mark.parametrize("damage", ["missing", "extra", "net", "show", "winner", "won"])
def test_replay_validates_settlement_when_actions_end(damage):
    record = capture(_check_down(_deal([1000] * 4)))
    result = record["result"]
    if damage == "missing":
        record["events"].pop()
    elif damage == "extra":
        record["events"].append(record["events"][-1].copy())
    elif damage == "net":
        result["net"][0] += 1
    elif damage == "show":
        result["show"] = False
    elif damage == "winner":
        winner = result["pots"][0]["winners"][0]
        result["pots"][0]["winners"][0] = float(winner)
    else:
        result["won"][0] = float(result["won"][0])
    # No later result is fed back into an ordinary earlier decision.
    assert _frame(record, 0)["actor"] == 0
    with pytest.raises(ValueError):
        _frame(record, len(record["events"]) - 2)


def test_replay_never_substitutes_filler_for_missing_public_cards():
    record = capture(_check_down(_deal([1000] * 4)))
    record["board"] = []
    with pytest.raises(ValueError):
        _frame(record, 4)
