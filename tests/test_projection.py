import asyncio
import json
from copy import deepcopy
from pathlib import Path

import pytest

from backend.poker.engine import Game
from backend.poker.engine.public import table_view
from backend.poker.engine.settings import LOCAL_MODES, STYLES, draw_settings
from backend.poker.session import Session
from backend.poker.session.events import Before, action_cues
from backend.poker.session.feed import HandFeed
from backend.poker.storage import Store
from backend.poker.tournament import Progress, Record


def config(n=4, stack=20000):
    return dict(bots=["normal"] * (n - 1), small=100, interval=20, stack=stack)


def test_legacy_snapshot_and_preferences_read_only(tmp_path):
    old = json.loads(
        (Path(__file__).parent / "fixtures/v01.json").read_text(encoding="utf8")
    )
    db = Store(tmp_path / "test.db")
    with db.db() as sql:
        sql.execute(
            "insert into preferences values (1,?)", (json.dumps(old["settings"]),)
        )
        for k in ("mid", "end"):
            sql.execute(
                "insert into saves values(?,0,'old',?)", (k, json.dumps(old[k]))
            )
    assert db.settings()["styles"] == ["balanced"] * 5
    for k in ("mid", "end"):
        g, watch, progress = db.resume(k)
        assert not watch and progress.closed == int(k == "end")
        assert all(not r.hands for r in progress.records)
        assert g.settings["bots"] == old["settings"]["bots"]
        assert g.settings["styles"] == ["balanced"] * 5
        assert g.board == old[k]["game"]["board"]
        assert g.deck == old[k]["game"]["deck"]
        current = db.save(g, watch, progress)
        assert db.load(current)[0].snapshot() == g.snapshot()
        with db.db() as con:
            assert (
                json.loads(
                    con.execute("select state from saves where id=?", (k,)).fetchone()[
                        0
                    ]
                )
                == old[k]
            )


def test_draw_once_information_barrier_and_resume(tmp_path):
    async def exercise():
        db = Store(tmp_path / "t.db")
        s = Session(db)
        cfg = {**config(), "bots": ["random"] * 3, "styles": ["random"] * 3}
        s.command(dict(op="new", settings=cfg, version=s.version))
        assert s.batch[0]["kind"] == "deal"
        assert s.batch[0]["order"][-1] == s.game.dealer
        assert db.settings() == cfg
        for index, seat in enumerate(s.game.seats[1:], 1):
            assert seat.mode in LOCAL_MODES
            assert s.game.settings["styles"][index - 1] in STYLES
            assert s.seat_info(index, s.epoch) == dict(
                chips=seat.chips, depth=seat.chips / 200, win_rate=None, average=None
            )
            assert s.seat_info(index, s.epoch, True) == dict(
                mode=seat.mode, style=s.game.settings["styles"][index - 1]
            )
        with s.subscribe() as q:
            assert "cues" not in q.get_nowait()
            s.report()
            for state in (q.get_nowait(), s.response()):
                assert not {"seed", "deck", "settings", "burn"} & state["game"].keys()
                assert all(
                    not {"mode", "style"} & t.keys() for t in state["game"]["seats"]
                )
        before = deepcopy(s.game.settings)
        old_epoch = s.epoch
        saved = await s.save(s.version)
        s.command(dict(op="load", version=s.version, id=saved))
        assert s.game.settings == before and s.batch == []
        with pytest.raises(ValueError):
            s.seat_info(1, old_epoch, True)
        s.replace()

    asyncio.run(exercise())


def test_no_automatic_paid_seat():
    seen = []

    def choose(seq):
        seen.append(seq)
        return seq[-1]

    cfg = {**config(2), "bots": ["random"], "styles": ["random"]}
    assert draw_settings(cfg, choose)["bots"] == ["hard"]
    assert seen == [LOCAL_MODES, STYLES]


def test_two_hand_example_and_ties():
    r = Record()
    r.credit(400, 200)
    r.credit(-300, 300)
    assert r.public(150, 300) == dict(chips=150, depth=0.5, win_rate=0.5, average=0.5)
    r.credit(0, 300)
    assert r.public(600, 300)["win_rate"] == pytest.approx(1 / 3)


def test_side_win_net_loss_is_not_profit():
    g = Game(config(3), 21)
    p = Progress.begin(g)
    g.done = True
    for seat, paid, won in zip(g.seats, [500, 1000, 1000], [1500, 750, 250]):
        seat.paid = paid
        seat.won = won
    assert p.finish(g) and not p.finish(g)
    assert p.records[1] == Record(1, 0, -1.25)


def test_all_in_isolation_no_early_result_or_duplicate():
    g = Game(config(), 505)
    feed = HandFeed()
    p = Progress.begin(g)
    g.act("fold")
    folded = g.events[-1][1]
    g.act("allin")
    assert not g.show and not g.done
    assert all(not s["hole"] for s in table_view(g)["seats"][1:])
    while not g.done:
        pre = Before.capture(g)
        g.act("call")
    cues = feed.commit(g, pre, p.records, False)
    assert [e["kind"] for e in cues] == ["act", "collect", "open"]
    p.finish(g)
    assert not feed.records[1].hands
    results = g.snapshot()
    for street, count in enumerate([0, 3, 4, 5]):
        v = feed.view(g)
        assert (
            len(v["board"]) == count
            and v["street"] == street
            and not v["done"]
            and not v["over"]
        )
        assert not any(pot["winners"] for pot in v["pots"])
        assert not v["best"]
        for i, s in enumerate(v["seats"]):
            assert not s["label"] and not s["won"] and not s["rank"]
            assert bool(s["hole"]) == (i == 0 or i != folded)
            assert s["chips"] + s["paid"] == 20000
        cues = feed.step(g)
    assert any(c["kind"] == "award" for c in cues)
    assert feed.view(g)["done"] and g.snapshot() == results
    with pytest.raises(ValueError):
        feed.step(g)


def test_skip_and_loaded_settlement_cannot_pay_twice(tmp_path):
    async def exercise():
        s = Session(Store(tmp_path / "db"))
        g = Game(config(2, 200), 51)
        s.replace(g, new=True)
        s._act(("call", 0))
        assert s.feed.reveal == 0
        saved = await s.save(s.version)
        final = g.snapshot()
        assert s.seat_info(1, s.epoch)["win_rate"] is None
        s.command(dict(op="skip", version=s.version))
        assert s.game.snapshot() == final and s.feed.reveal is None
        with pytest.raises(ValueError):
            s.command(dict(op="skip", version=s.version))
        assert s.progress.records[1].hands == 1
        s.command(dict(op="load", version=s.version, id=saved))
        assert s.game.snapshot() == final and s.progress.records[1].hands == 1
        assert s.feed.reveal is None and not s.batch
        s.replace()

    asyncio.run(exercise())


@pytest.mark.parametrize(
    "payment,action,accent",
    [
        (2999, "Raise", False),
        (3000, "Raise", True),
        (3001, "Raise", True),
        (3000, "All in", False),
    ],
)
def test_large_raise_threshold(payment, action, accent):
    g = Game(config(2), 1)
    g.events.append([0, 0, action, 500 + payment])
    cue = action_cues(g, Before(2000, 500, (500, 1000), 0))[0]
    assert cue["large"] is accent and cue["amount"] == payment
