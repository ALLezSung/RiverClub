"""Favorites must not become raw saves, and display must never become advice."""

import asyncio
import json
import sqlite3
from copy import deepcopy
from random import Random

import pytest
from httpx import ASGITransport, AsyncClient

from backend.poker.agents.reference import reference
from backend.poker.analysis.archive import capture
from backend.poker.analysis.review import Replay, review
from backend.poker.api import create_app
from backend.poker.engine import Game
from backend.poker.session import Session
from backend.poker.storage import Store

from .test_career import play, table


def test_replay_reuses_actions_without_sharing_views(monkeypatch):
    from backend.poker.engine.replay import apply_event

    record = capture(play(table(8)))
    replay = Replay(record)
    applied, observed = [], []

    def trace(game, event):
        applied.append(event)
        apply_event(game, event)

    monkeypatch.setattr("backend.poker.analysis.review.apply_event", trace)
    first = replay.frame(18, True, observed.append)
    assert len(applied) == 18 and first["game"]["seats"][1]["hole"]
    first["game"]["events"].clear()
    observed[0]["seats"].clear()
    for index, extra in [(19, 1), (19, 0), (17, 1), (8, 0), (10, 2)]:
        applied.clear()
        frame = replay.frame(index, False, observed.append)
        assert len(applied) == extra
        assert frame["game"]["events"] == record["events"][: index + 2]
        for view in (frame["game"], observed[-1]):
            assert all(not v["hole"] and "style" not in v for v in view["seats"][1:])
    assert replay.frame(replay.steps - 1)["game"]["pots"] == record["result"]["pots"]


def test_replay_cache_lifetime_and_replaced_favorite(tmp_path, monkeypatch):
    async def exercise():
        store = Store(tmp_path / "review.db")
        opened = []

        def build(hand):
            opened.append(hand["hand"])
            return Replay(hand)

        monkeypatch.setattr("backend.poker.library.Replay", build)
        store.journal.star("demo", capture(play(table(2))))
        async with AsyncClient(
            transport=ASGITransport(app=create_app(Session(store))),
            base_url="http://localhost",
        ) as api:
            path = "/api/review/demo"
            assert (await api.get(path)).is_success
            assert (await api.get(path + "?step=1&omni=true")).is_success
            assert len(opened) == 1
            assert (await api.post(path + "/close", json={})).is_success
            assert (await api.get(path)).is_success and len(opened) == 2
            # Another process may replace the payload while retaining the id.
            with store.db() as db:
                db.execute(
                    "update favorites set hand=? where id='demo'",
                    (json.dumps(capture(play(table(3)))),),
                )
            result = (await api.get(path)).json()
            assert len(result["game"]["seats"]) == 3 and len(opened) == 3
            with store.db() as db:
                db.execute("delete from favorites where id='demo'")
            assert (await api.get(path)).json()["detail"] == "找不到收藏"

    asyncio.run(exercise())


def test_replay_marks_only_the_positions_before_my_choices():
    # The hero opens and faces a re-raise on the same street, then acts last
    # on all three public streets. No extra frame requests are needed.
    replay = Replay(capture(play(table(2, 0), 500, 1000)))
    first = replay.frame(0, advisor=lambda _: None)
    assert first["hero_steps"] == [0, 2, 4, 6, 8]
    assert first["game"]["board"] == [] and len(first["game"]["events"]) == 2
    assert replay.frame(0, True, lambda _: None)["hero_steps"] == first["hero_steps"]
    for step in range(first["steps"]):
        frame = replay.frame(step, advisor=lambda _: None)
        assert (step in first["hero_steps"]) == (frame["game"]["actor"] == 0)
        assert ("hero_steps" in frame) == (step == 0)

    # A blind can be an automatic all-in. A fold, unlike a forced blind,
    # was a real decision and is the last available marker for that player.
    forced = capture(play(table(2, 1, 200)))
    assert review(forced, 0, advisor=lambda _: None)["hero_steps"] == []
    folded = capture(play(table(3, 0), "fold"))
    assert review(folded, 0, advisor=lambda _: None)["hero_steps"] == [0]


def test_allin_frame_order_and_final_accounting():
    g = play(table(2, 0, 200), "allin")
    record = capture(g)
    frames = [review(record, k) for k in range(6)]
    assert [len(f["game"]["board"]) for f in frames] == [0, 0, 3, 4, 5, 5]
    assert frames[0]["odds"] == 0.25
    assert frames[0]["steps"] == 6 and frames[0]["advice"]["option"]
    assert frames[0]["hero_steps"] == [0]
    assert all(not f["game"]["done"] and not f["game"]["best"] for f in frames[:-1])
    assert all(f["game"]["equity"] and f["game"]["runout"] for f in frames[1:-1])
    assert frames[-1]["net"] == g.seats[0].chips - 200
    assert frames[-1]["game"]["pots"] == g.pots
    with pytest.raises(ValueError):
        review(record, 6)


def test_visibility_does_not_touch_advice():
    g = play(table(), 500, "fold", "call", "check", 500, "call", "check", "check")
    data = capture(g)
    before = deepcopy(data)
    observed = []

    def inspect(view):
        observed.append(view)
        assert all(not s["hole"] for s in view["seats"][1:])
        assert not any("mode" in s or "style" in s for s in view["seats"])
        assert not ({"result", "seed", "deck", "burn"} & view.keys())
        return reference(view)

    steps = review(data, 0)["steps"]
    for i in range(steps):
        observed.clear()
        a, b = review(data, i, False, inspect), review(data, i, True, inspect)
        assert a["advice"] == b["advice"] and a["odds"] == b["odds"]
        if observed:
            assert len(observed) == 2 and observed[0] == observed[1]
        assert all(len(s["hole"]) == 2 and "style" in s for s in b["game"]["seats"])
        assert not a["game"]["seats"][1]["hole"]
    assert data == before
    other = deepcopy(data)
    other["players"][1]["mode"] = "ai"
    other["players"][2]["style"] = "nit"
    other["players"][1]["hole"], other["players"][2]["hole"] = (
        other["players"][2]["hole"],
        other["players"][1]["hole"],
    )
    other["board"].reverse()
    other["result"]["won"] = [0, 0, 1000]
    assert review(other, 0, True)["advice"] == review(data, 0, False)["advice"]


def test_retained_advisor_and_omniscient_display_do_not_alias_record():
    hand = capture(play(table(), 500, "fold", "call"))
    original = deepcopy(hand)
    retained = []
    frame = review(hand, 0, True, advisor=retained.append)
    assert not retained[0]["seats"][1]["hole"]
    assert "mode" not in retained[0]["seats"][1]
    retained[0]["events"].clear()
    frame["game"]["seats"][1]["hole"].clear()
    assert frame["game"]["events"] and hand == original


def test_replay_random_action_traces_with_dead_seats():
    rng = Random(5801)
    count = 0
    for n in range(2, 9):
        g = Game(
            dict(bots=["normal"] * (n - 1), small=100, stack=600, interval=1), n + 4
        )
        for _ in range(20):
            while not g.done:
                legal = g.legal()
                choices = ["check" if legal["check"] else "call"]
                if legal["allin"]:
                    choices.append("allin")
                if legal["fold"]:
                    choices.append("fold")
                if legal["minimum"]:
                    choices.append("raise")
                g.act(rng.choice(choices), legal["minimum"] or 0)
            hand = capture(g)
            steps = review(hand, 0, advisor=lambda _: None)["steps"]
            a = review(hand, steps - 1)
            assert a["game"]["events"] == g.events
            assert a["game"]["pots"] == g.pots
            assert a["game"]["board"] == g.board
            assert [s["chips"] for s in a["game"]["seats"]] == [
                s.chips for s in g.seats
            ]
            count += 1
            if len(g.alive()) == 1:
                break
            g.start()
    assert count > 10


def test_library_end_to_end_isolated_and_preserved(tmp_path):
    async def test():
        db = Store(tmp_path / "local.db")
        key = db.set_profile(
            "Bot name", "https://example.org/", "PrivateModel", "SecretTestOnly"
        )
        cfg = dict(bots=["ai:" + key], styles=["nit"], small=100, stack=200, interval=1)
        db.settings(cfg)
        db.effects(dict(ink="four"))
        called = []

        async def impossible(*args):
            called.append(args)
            raise AssertionError

        s = Session(db, impossible)
        async with AsyncClient(
            transport=ASGITransport(app=create_app(s)), base_url="http://localhost"
        ) as api:

            async def cmd(op, **kw):
                response = await api.post(
                    "/api/play", json={"version": s.version, "op": op, **kw}
                )
                assert response.status_code == 200, response.text
                return response.json()

            g = Game(cfg, 1)
            assert g.actor == 0
            s.replace(g, new=True)
            assert (await api.get("/api/career")).status_code == 400
            await cmd("act", action="allin")
            assert (await api.get("/api/career.csv")).status_code == 400
            await cmd("skip")
            assert g.done and not db.journal.recent()["items"]
            await cmd("star")
            await cmd("star")
            await cmd("save")
            saved = db.saves()[0]["id"]
            await cmd("menu")
            history = (await api.get("/api/history")).json()
            assert len(history["items"]) == 1
            item = history["items"][0]
            assert "BB" in item["title"] and str(g.hand) in item["title"]
            star = item["id"]
            raw = db.journal.get(star)
            for x in (
                "deck",
                "burn",
                "seed",
                "settings",
                "profile",
                "progress",
                "model",
                "key",
                "secret",
                "response",
                "url",
                "PrivateModel",
                key,
                "ai:",
            ):
                assert x not in str(raw)
            path = "/api/history/" + star + "/rename"
            assert (await api.post(path, json={"title": "  "})).status_code == 400
            assert (await api.post(path, json={"title": "我的决赛"})).status_code == 200
            assert db.journal.recent()["items"][0]["title"] == "我的决赛"
            stats = (await api.get("/api/career")).json()
            assert "last" not in stats
            assert stats["totals"]["hands"] == stats["totals"]["finished"] == 1
            for omni in [False, True, False]:
                response = await api.get(
                    "/api/review/" + star, params=dict(omni=omni, step=0)
                )
                seat = response.json()["game"]["seats"][1]
                assert bool(seat["hole"]) == omni
                if omni:
                    assert seat["mode"] == "ai" and seat["style"] == "nit"
                else:
                    assert not {"mode", "style"} & seat.keys()
                assert not called
            assert (await api.get("/api/career")).json() == stats
            export = (await api.get("/api/career.csv")).content.decode("utf-8-sig")
            assert all(
                text in export for text in ["VPIP", "3-Bet", "累计 BB", "摊牌牌型"]
            )
            assert all(
                x not in export
                for x in [
                    "PrivateModel",
                    key,
                    "SecretTestOnly",
                    *g.seats[1].hole,
                    *g.seats[0].hole,
                    "我的决赛",
                ]
            )
            assert (
                await api.post("/api/career/clear", json=dict(confirm=""))
            ).status_code == 400
            assert (
                await api.post("/api/career/clear", json=dict(confirm="清空统计"))
            ).status_code == 200
            assert db.journal.stats()["totals"]["hands"] == 0 and db.journal.exists(
                star
            )
            assert (
                db.settings() == cfg
                and db.effects()["ink"] == "four"
                and db.profile(key)["model"] == "PrivateModel"
            )
            assert (await cmd("load", id=saved))["starred"]
            assert db.journal.stats()["totals"]["hands"] == 0
            current = db.journal.recent()["items"][0]
            delete = f"/api/history/{star}/delete"
            edit = {"revision": current["revision"]}
            assert (await api.post(delete, json=edit)).status_code == 400
            await cmd("menu")
            before = db.saves(), db.journal.stats()
            assert (await api.post(delete, json={})).status_code == 400
            old = {"revision": item["revision"]}
            assert (await api.post(delete, json=old)).status_code == 409
            stale = await api.post(path, json={**old, "title": "旧窗口"})
            assert (
                stale.status_code == 409 and stale.json()["code"] == "favorite_conflict"
            )
            assert db.journal.recent()["items"] == [current]
            assert (await api.post(delete, json=edit)).status_code == 200
            assert (await api.post(delete, json=edit)).status_code == 409
            assert (await api.get("/api/review/" + star)).status_code == 400
            assert not db.journal.recent()["items"]
            assert (db.saves(), db.journal.stats()) == before
            assert not (await cmd("load", id=saved))["starred"]
            await cmd("star")
            await cmd("menu")
            assert (await api.post(delete, json=edit)).status_code == 409
            assert db.journal.get(star) == raw
            assert not called

    asyncio.run(test())


def test_favorite_legacy_delete_and_rollback(tmp_path):
    path = tmp_path / "legacy.db"
    store = Store(path)
    record = capture(play(table(2, 0, 200), "allin"))
    store.journal.star("hand", record)
    with store.db() as db:
        db.execute("drop table favorite_meta")
    store = Store(path)
    journal = store.journal
    row = journal.recent()["items"][0]
    assert row["revision"] == "legacy"
    journal.star("hand", record)
    assert journal.recent()["items"] == [row]
    with store.db() as db:
        db.execute("update favorites set title=cast(x'ff' as text), stamp='invalid'")
    assert journal.recent()["items"] == [dict(row, stamp=None)]
    revision = journal.rename("hand", "保留", row["revision"])
    with store.db() as db:
        db.execute(
            "create trigger fail before delete on favorite_meta "
            "begin select raise(abort,'failure'); end"
        )
    with pytest.raises(sqlite3.Error):
        journal.delete("hand", revision)
    assert journal.get("hand") == record
    assert journal.recent()["items"][0]["revision"] == revision
    with store.db() as db:
        db.execute("drop trigger fail")
    journal.delete("hand", revision)
    assert journal.recent() == {"items": [], "more": False}
