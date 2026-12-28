import asyncio
import json
from dataclasses import replace
from random import Random

import pytest

from backend.poker.analysis.career import Result, accumulate, blank, category, portrait
from backend.poker.engine import Game
from backend.poker.engine.line import decisions
from backend.poker.engine.positions import depth_bucket, hand_code, position
from backend.poker.engine.public import table_view
from backend.poker.session import Session
from backend.poker.storage import Store


def table(n=3, dealer=0, stack=20000, small=100):
    for seed in range(100):
        g = Game(
            dict(bots=["normal"] * (n - 1), small=small, stack=stack, interval=20), seed
        )
        if g.dealer == dealer:
            return g
    raise AssertionError


def play(g, *actions):
    for a in actions:
        if type(a) is int:
            g.act("raise", a)
        else:
            g.act(a)
    while not g.done:
        g.act("check" if g.legal()["check"] else "call")
    return g


def aggregate(g):
    book = blank()
    accumulate(book, Result.from_game(g), True)
    return book


def test_partial_and_folded_bets_count_once():
    g = table()
    assert table_view(g)["pots"] == [dict(amount=300, winners=[])]
    g.act("raise", 500)
    g.act("fold")
    assert table_view(g)["pots"] == [dict(amount=800, winners=[])]
    for s, paid in zip(g.seats, [300, 100, 500]):
        s.paid = paid
    g.seats[0].chips = 0
    assert [p["amount"] for p in table_view(g)["pots"]] == [700, 200]


def test_forced_blinds_complete_and_free_check():
    g = play(table(dealer=1), "call", "call", "check")
    m = aggregate(g)["metrics"]
    assert m["VPIP"] == [0, 1] and m["PFR"] == [0, 1]
    assert m["Limp"] == m["大盲防守"] == [0, 0]
    assert m["AF"] == m["Agg%"] == [0, 0]
    g = play(table(dealer=2), "call", "call", "check")
    m = aggregate(g)["metrics"]
    assert m["VPIP"] == m["Limp"] == [1, 1] and m["PFR"] == [0, 1]
    g = play(table(n=2, dealer=1, stack=200), "call")
    m = aggregate(g)["metrics"]
    assert m["All-in"] == [0, 0] and m["VPIP"] == [0, 1] and m["WTSD"] == [1, 1]


def test_preflop_opportunities_and_sizes():
    g = play(table(), 500, 1500, "fold", "fold")
    book = aggregate(g)
    m = book["metrics"]
    assert m["RFI"] == m["ATS"] == m["PFR"] == m["Fold to 3-Bet"] == [1, 1]
    assert m["开池尺度"] == [2.5, 1]
    assert m["4-Bet"] == [0, 1] and m["3-Bet"] == [0, 0] and m["WTSD"] == [0, 0]
    assert book["sizes"][0] == [0, 1, 0, 0]
    m = aggregate(play(table(), 500, 1500, "fold", 3500, "fold"))["metrics"]
    assert m["4-Bet"] == [1, 1] and m["Fold to 3-Bet"] == [0, 1]
    m = aggregate(play(table(dealer=1), 500, "fold", 1500, "fold"))["metrics"]
    assert m["3-Bet"] == m["大盲防守"] == [1, 1]
    assert m["3-Bet 尺度"] == [7.5, 1]


def test_allin_call_incomplete_and_complete_raise():
    call = aggregate(play(table(n=2), "allin", "call"))["metrics"]
    assert call["All-in"] == call["PFR"] == [1, 1]
    g = play(table(n=2, dealer=1, stack=500), "allin", "allin")
    m = aggregate(g)["metrics"]
    assert m["面对全下跟注"] == m["VPIP"] == m["All-in"] == [1, 1]
    assert m["PFR"] == [0, 1] and m["3-Bet"] == [0, 0]
    g = play(table(dealer=1, stack=750), 500, "fold", "allin", "call")
    m = aggregate(g)["metrics"]
    assert m["PFR"] == [1, 1] and m["3-Bet"] == [0, 0] and m["3-Bet 尺度"] == [0, 0]
    assert m["All-in"] == [1, 1] and m["面对全下跟注"] == [0, 0]
    g = play(table(dealer=1, stack=800), 500, "fold", "allin", "call")
    assert aggregate(g)["metrics"]["3-Bet"] == [1, 1]


def test_postflop_aggression_and_showdown():
    m = aggregate(play(table(), 500, "fold", "call", "check", 600, "fold"))["metrics"]
    assert m["C-Bet"] == m["WWSF"] == m["Agg%"] == [1, 1] and m["AF"] == [1, 0]
    assert m["WTSD"] == [0, 1]
    m = aggregate(play(table(dealer=1), 500, "fold", "call", "check", 600, "fold"))[
        "metrics"
    ]
    assert m["Fold to C-Bet"] == [1, 1] and m["Check-Raise"] == m["Donk Bet"] == [0, 1]
    assert m["Agg%"] == [0, 1] and m["WWSF"] == [0, 1]
    m = aggregate(play(table(dealer=1), 500, "fold", "call", 600, "call"))["metrics"]
    assert m["Donk Bet"] == m["WTSD"] == [1, 1] and m["W$SD"][1] == 1
    m = aggregate(
        play(
            table(dealer=1),
            500,
            "fold",
            "call",
            "check",
            600,
            1500,
            "call",
            "check",
            500,
            "call",
        )
    )["metrics"]
    assert m["Check-Raise"] == [1, 2] and m["Fold to C-Bet"] == [0, 1]
    assert m["AF"] == [1, 1] and m["Agg%"] == [1, 2]


def test_profit_and_depth_boundary_examples():
    assert [depth_bucket(x) for x in [10, 20, 40, 80, 150, 150.01]] == [
        "≤10",
        "10–20",
        "20–40",
        "40–80",
        "80–150",
        ">150",
    ]
    assert [position([0, 1], 0, 1, i) for i in (0, 1)] == ["HU-BTN", "HU-BB"]
    assert [
        category(hand_code(cards))
        for cards in [["5h", "5s"], ["2h", "Ah"], ["Ts", "Kd"], ["3s", "Jh"]]
    ] == ["口袋对子", "同花连张", "非同花高牌", "其他"]
    a = Result.from_game(play(table()))
    book = blank()
    for k, (net, big, place) in enumerate([(400, 200, 3), (-300, 300, 1)]):
        accumulate(book, replace(a, net=net, big=big, place=place), True)
    t = book["totals"]
    assert t["bb"] == 1 and t["profit"] == [400, 2] and t["loss"] == [-300, -1]
    assert t["finished"] == 2 and t["ranks"] == 4 and t["wins"] == 1
    assert book["cards"][a.code]["bb"] == 1 and "样本不足" not in portrait(book)


def test_random_public_decisions_match_live_engine():
    rng = Random(45)
    total = 0
    for n in range(2, 9):
        for seed in range(3):
            g = Game(
                dict(bots=["normal"] * (n - 1), small=100, stack=1500, interval=4), seed
            )
            for _ in range(30):
                start = tuple(s.chips + s.paid - s.won for s in g.seats)
                actions = []
                while not g.done:
                    v = table_view(g)
                    assert sum(p["amount"] for p in v["pots"]) == v["pot"]
                    legal = g.legal()
                    actions.append(
                        (
                            g.actor,
                            g.street,
                            g.nbet,
                            g.top,
                            g.inc,
                            legal,
                            sum(s.paid for s in g.seats),
                        )
                    )
                    options = ["check" if legal["check"] else "call"] * 4
                    if legal["fold"]:
                        options += ["fold"] * 2
                    if legal["allin"]:
                        options.append("allin")
                    if legal["minimum"]:
                        options.append("raise")
                    g.act(rng.choice(options), legal["minimum"] or 0)
                reconstructed = [
                    (d.actor, d.street, d.number, d.top, d.increment, d.legal, d.pot)
                    for d in decisions(start, g.events, g.sb, g.big)
                ]
                assert actions == reconstructed
                total += len(actions)
                if g.seats[0].hole:
                    aggregate(g)
                else:
                    assert Result.from_game(g) is None
                if len(g.alive()) == 1:
                    break
                g.start()
    assert total > 350


def test_snapshot_replay_and_once_only_ledger(tmp_path):
    async def run():
        store = Store(tmp_path / "db")
        s = Session(store)
        s.replace(table(2, 0, 200), new=True)
        assert store.journal.stats()["totals"]["hands"] == 0
        # Preserve an independent earlier branch, as in a pre-overwrite database.
        first = store.save(s.game, s.spectate, s.progress)
        s._act(("allin", 0))
        assert s.feed.reveal == 0
        with pytest.raises(ValueError):
            s.command(dict(op="star", version=s.version))
        final = await s.save(s.version)
        s.command(dict(op="skip", version=s.version))
        seen = store.journal.stats()
        assert seen["totals"]["hands"] == seen["totals"]["entries"] == 1
        assert not store.journal.recent()["items"]
        for _ in range(4):
            s.command(dict(op="load", id=final, version=s.version))
            s.report()
            s.state()
            s._publish(None)
            assert store.journal.stats() == seen
        s.command(dict(op="load", id=first, version=s.version))
        s._act(("call", 0))
        assert store.journal.stats()["totals"]["hands"] == 2
        s.replace()

    asyncio.run(run())


def test_bounded_rows_and_rollback(tmp_path):
    store = Store(tmp_path / "db")
    hand = Result.from_game(play(table()))
    for k in range(500):
        store.journal.record(str(k), "initial", hand)
    before = store.journal.stats()
    store.journal.record("499", "initial", hand)
    with pytest.raises(ValueError):
        store.journal.record("500", "initial", replace(hand, label="damaged"))
    assert store.journal.stats() == before and before["totals"]["hands"] == 500
    with store.db() as db:
        assert db.execute("select count(*) from career").fetchone()[0] == 1
        assert db.execute("select count(*) from favorites").fetchone()[0] == 0
    for forbidden in ("events", "deck", "url", "style", "hole", "model", "seed"):
        assert forbidden not in json.dumps(before)
