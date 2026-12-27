"""Cross-check actual choices, career and seat results against live hands."""

import csv
import json
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction
from random import Random

import pytest

from backend.poker.analysis.archive import capture
from backend.poker.analysis.career import (
    GROUPS,
    Result,
    accumulate,
    blank,
    portrait,
    report,
)
from backend.poker.analysis.export import export_csv
from backend.poker.analysis.review import review
from backend.poker.engine import DECK, Game
from backend.poker.storage import Store
from backend.poker.tournament import Progress

from .test_career import aggregate, play, table


def test_no_decision_does_not_imply_tight_play():
    forced = play(table(2, 1, 200), "call")
    walk = play(table(2, 1), "fold")
    book = blank()
    for game in (forced, walk):
        for _ in range(24):
            accumulate(book, Result.from_game(game), True)
        assert "暂不判断" in portrait(book)
    assert book["metrics"]["VPIP"] == book["metrics"]["PFR"] == [0, 48]
    assert book["metrics"]["WTSD"] == [24, 24]
    assert book["metrics"]["大盲防守"] == book["metrics"]["All-in"] == [0, 0]
    # Calling a shove without a raise option is a choice to enter. It is
    # not evidence that the player prefers calling to raising.
    shove = play(table(2, 1), "allin", "call")
    for _ in range(24):
        accumulate(book, Result.from_game(shove), True)
    assert book["metrics"]["VPIP"] == [24, 72]
    assert "更宽" in portrait(book) and "先跟注" not in portrait(book)
    assert "choices" not in report(book)


def test_limp_reraise_counts_as_pfr_but_starts_with_a_call():
    game = play(table(2, 0), "call", 600, 1600, "fold")
    book = blank()
    for _ in range(24):
        accumulate(book, Result.from_game(game), True)
    assert book["metrics"]["PFR"] == book["metrics"]["Limp"] == [24, 24]
    assert book["metrics"]["3-Bet"] == [24, 24]
    assert "先跟注" in portrait(book)


@pytest.mark.parametrize(
    "amount,bucket",
    [(399, 0), (400, 1), (749, 1), (750, 2), (1000, 2), (1001, 3)],
)
def test_bet_and_raise_thresholds(amount, bucket):
    game = play(table(2, 1), 500, "call", amount, "fold")
    expected = [int(i == bucket) for i in range(4)]
    assert aggregate(game)["sizes"][1] == expected
    # The flop pot is 1000, then the button bets 500. The call would
    # bring it to 2000. Only the increase beyond that call is a raise.
    game = play(table(2, 1), 500, "call", "check", 500, 500 + 2 * amount, "fold")
    book = aggregate(game)
    assert book["sizes"][1] == expected
    assert book["metrics"]["Check-Raise"] == [1, 1]
    assert book["metrics"]["Fold to C-Bet"] == [0, 1]


def side_pots(royal=False):
    game = table(3, 0, 1000)
    holes = ["KhKd", "AhAd", "QhQd"]
    for seat, start, pair in zip(game.seats, (1000, 750, 1250), holes, strict=True):
        seat.chips = start - seat.paid
        seat.hole = [pair[:2], pair[2:]]
    board = ("Ts Js Qs Ks As" if royal else "2h 5d 8c 9d 3s").split()
    known = board + [c for seat in game.seats for c in seat.hole]
    deck = [c for c in DECK if c not in known]
    draws = [deck.pop(), *board[:3], deck.pop(), board[3], deck.pop(), board[4]]
    game.deck = deck + draws[::-1]
    return play(game, "allin", "call", "call")


@pytest.mark.parametrize("royal", [False, True])
def test_made_hands_net_results_and_review(royal):
    game = side_pots(royal)
    assert [p["amount"] for p in game.pots] == [2250, 500]
    assert 0 in game.pots[1]["winners"]
    label = "皇家同花顺" if royal else "一对"
    net = 0 if royal else -500
    book = aggregate(game)
    assert book["totals"]["best"] == label
    assert book["totals"]["loss"] == (None if royal else [-500, -2.5])
    assert book["made"][label]["wins"] == 0
    assert book["metrics"]["WTSD"] == [1, 1]
    assert book["metrics"]["W$SD"] == book["metrics"]["WWSF"] == [0, 1]
    progress = Progress.begin(game)
    assert progress.finish(game) and not progress.finish(game)
    assert progress.records[0].public(1000 + net, 200) == {
        "chips": 1000 + net,
        "depth": (1000 + net) / 200,
        "win_rate": 0,
        "average": net / 200,
    }
    archive = capture(game)
    # At the short stack's decision, only 750 of the shove is eligible.
    frame = review(archive, 1, advisor=lambda view: None)
    assert frame["odds"] == pytest.approx(650 / (750 + 750 + 200))
    assert review(archive, frame["steps"] - 1)["net"] == net


def test_bad_progress_cannot_invent_results_or_overwrite_valid_save(tmp_path):
    game = side_pots()
    store = Store(tmp_path / "save.sqlite")
    progress = Progress.begin(game)
    progress.finish(game)
    original = store.save(game, False, progress)
    for seat, change in [
        (0, {"hands": 0}),
        (1, {"wins": 0}),
        (1, {"bb": 99}),
        (2, {"hands": 0, "bb": 0}),
    ]:
        damaged = progress.snapshot()
        damaged["records"][seat].update(change)
        with pytest.raises(ValueError):
            Progress.restore(game, damaged)
    assert store.resume(original)[2] == progress
    inconsistent = Progress.restore(game, progress.snapshot())
    inconsistent.records[1].bb += 1
    with pytest.raises(ValueError):
        store.save(game, False, inconsistent)
    assert [s["id"] for s in store.saves()] == [original]
    # Saving a migrated legacy hand carries no fabricated per-seat history.
    legacy = Progress.restore(game, None)
    assert Progress.restore(game, legacy.snapshot()) == legacy
    missing = legacy.snapshot()
    del missing["records"][0]["bb"]
    with pytest.raises(ValueError):
        Progress.restore(game, missing)


def test_resume_legacy_spectator_mid_tournament(tmp_path):
    game = play(table(5, 2, 1000), "allin", "call", "fold", "fold", "fold")
    assert game.seats[0].rank == 5
    game.start()
    game.act("call")
    store = Store(tmp_path / "spectator.sqlite")
    legacy = json.dumps({"version": 2, "game": game.snapshot(), "spectate": True})
    with store.db() as con:
        con.execute("insert into saves values('old',0,'spectator',?)", (legacy,))
    game, watching, progress = store.resume("old")
    assert watching and not game.done and progress.closed == 1
    assert progress.consistent(game) and all(r.hands == 0 for r in progress.records)
    first = store.save(game, True, progress)
    game, watching, progress = store.resume(first)
    play(game)
    assert progress.finish(game) and progress.consistent(game)
    assert [r.hands for r in progress.records] == [0, 1, 1, 1, 1]
    assert Result.from_game(game) is None
    settled = store.save(game, True, progress)
    game, watching, restored = store.resume(settled)
    assert watching and restored == progress
    game.start()
    restored.next_hand()
    pending = store.save(game, True, restored)
    assert store.resume(pending)[2].records == progress.records
    with store.db() as con:
        assert (
            con.execute("select state from saves where id='old'").fetchone()[0]
            == legacy
        )


def test_old_career_and_duplicate_commit_remain_bounded(tmp_path):
    db = Store(tmp_path / "local.sqlite")
    game = play(table(2, 1), "call", "check")
    hand = Result.from_game(game)
    legacy = blank()
    for k in range(30):
        accumulate(legacy, hand, not k)
    legacy.pop("choices", None)
    with db.db() as con:
        con.execute("insert into career values(1, ?)", (json.dumps(legacy),))
    assert "暂不判断" in portrait(db.journal.stats())
    with ThreadPoolExecutor(max_workers=4) as pool:
        generations = list(
            pool.map(lambda _: db.journal.record("same", "initial", hand), range(16))
        )
    assert set(generations) == {"initial"}
    book = db.journal.stats()
    assert book["totals"]["entries"] == 1 and book["totals"]["hands"] == 31
    assert book["choices"]["n"] == 1
    assert book["metrics"]["VPIP"] == [0, 31]
    db.journal.star("same", capture(game))
    db.journal.rename("same", "保留我的名字")
    db.journal.star("same", capture(game))
    db.journal.clear()
    assert db.journal.recent()["items"][0]["title"] == "保留我的名字"
    assert db.journal.record("new", "initial", hand) != "initial"
    now = db.journal.stats()
    assert now["totals"]["entries"] == now["totals"]["hands"] == 1
    with db.db() as con:
        assert con.execute("select count(*) from career").fetchone()[0] == 1
        assert con.execute("select count(*) from favorites").fetchone()[0] == 1


def test_unknown_or_damaged_aggregates_never_overwrite_the_stored_row(tmp_path):
    store = Store(tmp_path / "corrupt.sqlite")
    hand = Result.from_game(side_pots())
    book = blank()
    accumulate(book, hand, True)
    for patch in (
        {"schema": True},
        {"schema": 27},
        {"metrics": {**book["metrics"], "extra": [0, 1]}},
        {"cards": {"not a hand": book["cards"]["KK"]}},
        {"by_position": {}},
        {"choices": {"n": -1}},
    ):
        raw = json.dumps({**book, **patch})
        with store.db() as con:
            con.execute("insert or replace into career values(1, ?)", (raw,))
        with pytest.raises(ValueError):
            store.journal.record("new", "", hand)
        with store.db() as con:
            assert con.execute("select value from career").fetchone()[0] == raw


def test_thumbnail_recovery_and_public_fields_only(tmp_path):
    store = Store(tmp_path / "stars.sqlite")
    original = capture(side_pots())
    store.journal.star("my-hand", original)
    expected = store.journal.recent()
    with store.db() as con:
        info = json.loads(con.execute("select summary from favorites").fetchone()[0])
    for raw in (json.dumps({**info, "private": "omitted"}), "{}", "{", "null"):
        with store.db() as con:
            con.execute("update favorites set summary=?", (raw,))
        assert store.journal.recent() == expected
        assert store.journal.get("my-hand") == original
        with store.db() as con:
            assert con.execute("select summary from favorites").fetchone()[0] == raw


def test_export_preserves_nonzero_fractional_bb():
    game = table(2, 0, 100_000_000, 1_000_000)
    # At the maximum blind level, the button has one chip left. The
    # opponent's unmatched chips are returned before the two-chip showdown.
    game.hand = 24 * game.settings["interval"]
    game.seats[0].chips = 1
    game.seats[1].chips = 199_999_999
    game._deal()
    book = aggregate(game)
    tiny = 1 / 400_000_000
    assert book["totals"]["profit"] == [1, tiny]
    rows = list(csv.reader(export_csv(book).decode("utf-8-sig").splitlines()))
    assert float(rows[1][6]) == tiny
    assert all(float(r[-1]) == tiny for r in rows[-len(GROUPS) :])


def play_live(game, rng, counters, sizes):
    """Count at the live decision point, independently of recorded action replay."""
    entered = raised = False
    while not game.done:
        actor, street, level = game.actor, game.street, game.nbet
        legal = game.legal()
        seat = game.seats[actor]
        top, previous = game.top, seat.bet
        pot = sum(s.paid for s in game.seats)
        choices = ["check" if legal["check"] else "call"] * 6
        if legal["fold"]:
            choices += ["fold"] * 3
        if legal["minimum"] is not None:
            choices += ["raise"] * 2
        if legal["allin"]:
            choices += ["allin"]
        move = rng.choice(choices)
        target = 0
        if move == "raise":
            low = legal["minimum"]
            target = rng.randint(low, min(low + game.big * 2, legal["maximum"]))
        game.act(move, target)
        if actor:
            continue
        _, _, name, target = game.events[-1]
        attack = target > top
        if not street:
            entered |= target > previous
            raised |= attack
            if level in (2, 3) and legal["minimum"] is not None:
                row = counters[f"{level + 1}-Bet"]
                row[0] += target >= legal["minimum"]
                row[1] += 1
        else:
            counters["AF"][0] += attack
            counters["AF"][1] += target > previous and not attack
            counters["Agg%"][0] += attack
            counters["Agg%"][1] += name != "Check"
        counters["All-in"][0] += name == "All in"
        counters["All-in"][1] += legal["allin"]
        if attack:
            ratio = Fraction(target - top, pot + legal["call"])
            bucket = (
                int(ratio >= Fraction(2, 5))
                + int(ratio >= Fraction(3, 4))
                + int(ratio > 1)
            )
            sizes[street][bucket] += 1
    if game.seats[0].hole:
        for key, hit in [("VPIP", entered), ("PFR", raised)]:
            counters[key][0] += hit
            counters[key][1] += 1


def test_random_tournaments_compare_live_prices_actions_and_stack_changes():
    rng = Random(971812)
    book = blank()
    counters = {
        key: [0, 0] for key in ("VPIP", "PFR", "3-Bet", "4-Bet", "AF", "Agg%", "All-in")
    }
    sizes = [[0] * 4 for _ in range(4)]
    played = watched = 0
    career_bb = Fraction(0)
    for count in range(2, 9):
        for _ in range(6):
            game = Game(
                {
                    "small": 100,
                    "stack": rng.choice([500, 2105, 8000]),
                    "bots": ["normal"] * (count - 1),
                    "interval": 2,
                },
                rng.getrandbits(64),
            )
            progress = Progress.begin(game)
            results = [[] for _ in game.seats]
            for _ in range(40):
                starts = [s.chips + s.paid - s.won for s in game.seats]
                play_live(game, rng, counters, sizes)
                assert progress.finish(game) and not progress.finish(game)
                for start, seat, record, expected in zip(
                    starts, game.seats, progress.records, results, strict=True
                ):
                    if start:
                        expected.append(Fraction(seat.chips - start, game.big))
                    assert record.hands == len(expected)
                    assert record.wins == sum(x > 0 for x in expected)
                    assert record.bb == pytest.approx(float(sum(expected)))
                assert Progress.restore(game, progress.snapshot()) == progress
                hand = Result.from_game(game)
                if starts[0]:
                    accumulate(book, hand, game.hand == 1)
                    played += 1
                    career_bb += Fraction(game.seats[0].chips - starts[0], game.big)
                else:
                    assert hand is None
                    watched += 1
                if len(game.alive()) == 1:
                    break
                game.start()
                progress.next_hand()
    assert played > 100 and watched > 20
    assert book["totals"]["hands"] == played
    assert book["totals"]["bb"] == pytest.approx(float(career_bb))
    assert book["sizes"] == sizes
    for k, row in counters.items():
        assert book["metrics"][k] == row
    for dimension, maximum in zip(GROUPS, (169, 10, 6, 7, 4, 10), strict=True):
        assert len(book[dimension]) <= maximum
        n = sum(row["n"] for row in book[dimension].values())
        assert n == (book["metrics"]["W$SD"][1] if dimension == "made" else played)


def test_unreadable_favorite_does_not_block_an_entire_history_page(tmp_path):
    store = Store(tmp_path / "history.sqlite")
    journal = store.journal
    original = capture(side_pots())
    for key in ("previous", "bad", "recent"):
        journal.star(key, original)
    with store.db() as con:
        con.execute("update favorites set summary='not-json', hand='{}' where id='bad'")
    first = journal.recent(limit=2)
    assert first["more"] and first["unavailable"] == 1
    assert [r["id"] for r in first["items"]] == ["recent"]
    assert [r["id"] for r in journal.recent(offset=2)["items"]] == ["previous"]
    assert journal.exists("bad") and journal.get("bad") == {}


def test_stored_totals_must_agree_with_group_counters_and_signed_extrema(tmp_path):
    store = Store(tmp_path / "totals.sqlite")
    book = aggregate(side_pots())
    t = book["totals"]
    for update in (
        {"totals": {**t, "profit": [-3, -0.01]}},
        {"totals": {**t, "loss": [20, 0.10]}},
        {"totals": {**t, "ranks": 99}},
        {"totals": {**t, "best": ""}},
        {"choices": dict(n=0, entries=0, raises=0, can_raise=0, expected=65)},
        {
            "by_position": {
                k: {**row, "vpip": int(not row["vpip"]), "pfr": 0}
                for k, row in book["by_position"].items()
            }
        },
    ):
        raw = json.dumps({**book, **update})
        with store.db() as db:
            db.execute("insert or replace into career values(1,?)", (raw,))
        with pytest.raises(ValueError):
            store.journal.stats()
