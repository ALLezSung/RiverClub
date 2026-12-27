import random

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from pokerkit import Automation, NoLimitTexasHoldem, StandardHighHand

from backend.poker.agents.local import choose, score
from backend.poker.engine import DECK, Game


def game(n=6, small=100, stack=20000):
    return Game(
        dict(small=small, stack=stack, interval=20, bots=["normal"] * (n - 1)), 6
    )


def arrange(g, board, hands):
    # Force a showdown fixture while preserving exactly one copy of each card.
    g.board = board.split()
    for i, s in enumerate(g.seats):
        s.hole = hands[i].split()
    taken = g.board + sum((s.hole for s in g.seats), [])
    g.deck = [c for c in DECK if c not in taken]
    g.burn = []


def test_short_and_cap():
    g = game()
    for v in [500, 1200, 3000]:
        g.act("raise", v)
    assert g.legal()["minimum"] == 4800
    g.seats[g.actor].chips = 3500
    g.seats[g.bb].chips += 16500
    g.act("allin")
    assert g.actor == g.sb and g.nbet == 4
    assert g.legal()["minimum"] == 5300 and g.legal()["call"] == 3400
    assert g.view()["pot"] == 8500
    g.act("raise", 8000)
    assert g.view()["pot"] == 16400 and g.nbet == 5
    assert not g.legal()["allin"] and not g.legal()["minimum"]
    with pytest.raises(ValueError):
        g.act("raise", 18000)
    while not g.street:
        g.act("call")
    assert g.nbet == 0 and g.legal()["check"]
    with pytest.raises(ValueError):
        g.act("fold")


def test_oracle_and_custom_rule():
    # PokerKit gives the same first minimum but has no custom 5-bet cap by default.
    state = NoLimitTexasHoldem.create_state(
        tuple(Automation), False, 0, (100, 200), 200, 20000, 6
    )
    g = game()
    for v in (500, 1200, 3000, 7500):
        assert state.min_completion_betting_or_raising_to_amount == g.legal()["minimum"]
        state.complete_bet_or_raise_to(v)
        g.act("raise", v)
    assert state.can_complete_bet_or_raise_to()
    assert g.legal()["minimum"] is None


def test_heads_up():
    g = game(2)
    assert g.actor == g.dealer == g.sb
    assert g.legal()["fold"]
    g.act("call")
    assert g.actor == g.bb and g.legal()["check"]
    g.act("check")
    assert g.actor == g.bb and g.street == 1
    for v in [200, 400, 600, 800, 1000]:
        g.act("raise", v)
    assert g.nbet == 5 and g.legal()["minimum"] is None


def test_dead_button():
    g = game(4)
    old_bb = g.bb
    recipient = g.actor
    g.seats[recipient].chips += g.seats[old_bb].chips
    g.seats[old_bb].chips = 0
    arrange(
        g,
        "2s 3s 7s 9h Qd",
        [
            "As Ks" if i == recipient else ["4c 5h", "Jd 6s", "5d 6c", "2d 8c"][i]
            for i in range(4)
        ],
    )
    g.act("call")
    g.act("fold")
    g.act("fold")
    assert g.done and g.seats[old_bb].rank == 4
    g.start()
    assert g.sb == -1 and g.bb == recipient
    while not g.done:
        g.act("fold")
    g.start()
    assert g.sb == recipient and g.dealer == old_bb
    while g.street == 0:
        g.act("check" if g.legal()["check"] else "call")
    assert g.actor == recipient


def test_dead_money_split():
    g = game(5, 1, 100)
    arrange(g, "As Ks Qs Js Ts", ["2h 3h", "4h 5h", "6h 7h", "8h 9h", "Th Jh"])
    g.act("raise", 5)
    g.act("raise", 8)
    g.act("call")
    for _ in range(3):
        g.act("fold")
    # Directly settle a river tie with these contributions.
    g.finish()
    assert sorted(s.won for s in g.seats) == [0, 0, 0, 12, 12]
    assert len(g.pots) == 1


def test_sidepots():
    g = game(4, 100, 4000)
    arrange(g, "2d 4h 7s 8d Jc", ["Ac As", "Kh Ks", "Qh Qd", "Tc Td"])
    for s, n in zip(g.seats, [1000, 3000, 5000, 7000]):
        s.chips = 0
        s.bet = s.paid = n
    g.finish()
    assert [s.chips for s in g.seats] == [4000, 6000, 4000, 2000]
    assert [p["amount"] for p in g.pots] == [4000, 6000, 4000]


@pytest.mark.parametrize("total,reopens", [(1499, False), (1500, True), (1700, True)])
def test_cumulative_reopening(total, reopens):
    g = game(6)
    for n in [500, 1000]:
        g.act("raise", n)
    g.act("call")
    for n in (1300, total):
        s = g.seats[g.actor]
        g.seats[g.bb].chips += s.chips + s.bet - n
        s.chips = n - s.bet
        g.act("allin")
    g.act("fold")
    g.act("call")
    assert g.nbet == 3
    assert g.legal()["minimum"] == (total + 500 if reopens else None)


def test_hidden_and_restore():
    g = game()
    v = g.view(g.actor)
    assert len([s for s in v["seats"] if s["hole"]]) == 1
    assert not set(v) & {"deck", "seed", "burn", "settings"}
    other = (g.actor + 1) % 6
    g.seats[other].hole[0], g.deck[0] = g.deck[0], g.seats[other].hole[0]
    assert g.view(g.actor) == v
    assert choose(v, "hard", 23) == choose(g.view(g.actor), "hard", 23)
    other = Game.restore(g.snapshot())
    while not g.done:
        a = "check" if g.legal()["check"] else "call"
        g.act(a)
        other.act(a)
        assert g.snapshot() == other.snapshot()


@pytest.mark.parametrize("interval", [20, 0])
def test_level(interval):
    g = game()
    g.settings["interval"] = interval
    for _ in range(20):
        while not g.done:
            g.act("fold")
        g.start()
    assert g.hand == 21 and g.big == (300 if interval else 200)


@settings(max_examples=60, deadline=None)
@given(st.integers(2, 8), st.integers(1, 50000))
def test_conservation(n, seed):
    g = game(n)
    rng = random.Random(seed)
    for _ in range(120):
        g.validate()
        if g.done:
            if len(g.alive()) == 1:
                break
            g.start()
            continue
        legal = g.legal()
        actions = ["call", "fold"] if legal["fold"] else ["check"]
        if legal["allin"]:
            actions.append("allin")
        if legal["minimum"]:
            actions += ["raise"] * 3
        g.act(rng.choice(actions), legal["minimum"] or 0)


def test_rollout_rank():
    rng = random.Random(27)
    for _ in range(400):
        cards = rng.sample(DECK, 9)
        a, b = cards[:7], cards[:5] + cards[7:]

        def oracle(c):
            return StandardHighHand.from_game("".join(c[5:]), "".join(c[:5]))

        assert (score(a) > score(b), score(a) == score(b)) == (
            oracle(a) > oracle(b),
            oracle(a) == oracle(b),
        )
