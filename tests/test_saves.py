"""Slot ownership, older SQLite layouts and conflicting list actions."""

import asyncio
import json
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

import pytest

from backend.poker.engine import Game
from backend.poker.session import Session
from backend.poker.storage import Store
from backend.poker.storage.saves import SaveConflict
from backend.poker.tournament import Progress

from .test_career import play
from .test_review_session_02 import client_for

CONFIG = dict(stack=20000, small=100, interval=1, bots=["normal"])


@pytest.mark.parametrize("custom", [True, False])
def test_slot_lifetime_and_dynamic_summary(tmp_path, monkeypatch, custom):
    async def run():
        store = Store(tmp_path / "game.db")
        session = Session(store)
        session.replace(Game(CONFIG, 1), new=True)
        # Repeated clicks can arrive in the same millisecond.
        with monkeypatch.context() as patch:
            patch.setattr("backend.poker.storage.saves.time.time", lambda: 3)
            ids = await asyncio.gather(
                *(session.save(session.version) for _ in range(5))
            )
        (first,) = store.saves()
        assert set(ids) == {first["id"]} and first["stamp"] > 3000
        assert first["title"] == "第 1 手 · 2 人桌 · 100/200"
        session.command(dict(op="menu", version=session.version))
        if custom:
            # The name is identical to the generated one. Preserve the user's choice.
            first = store.slots.rename(first["id"], first["revision"], first["title"])
        session.command(dict(op="new", version=session.version, settings=CONFIG))
        second = await session.save(session.version)
        assert second != first["id"]
        untouched = store.load(second)[0].snapshot()
        session.command(dict(op="load", version=session.version, id=first["id"]))
        session.command(dict(op="act", action="fold", version=session.version))
        session.command(dict(op="next", version=session.version))
        assert await session.save(session.version) == first["id"]
        latest, other = store.saves()
        assert latest["custom"] == custom and latest["stamp"] > first["stamp"]
        assert latest["summary"] == "第 2 手 · 2 人桌 · 150/300"
        assert latest["title"] == (first["title"] if custom else latest["summary"])
        assert store.load(latest["id"])[0].snapshot() == session.game.snapshot()
        assert other["id"] == second and store.load(second)[0].snapshot() == untouched
        session.replace()

    asyncio.run(run())


@pytest.mark.parametrize("version", [1, 2, 3])
def test_old_database_open_rename_overwrite_delete(tmp_path, version):
    path = tmp_path / "legacy.db"
    if version == 1:
        # Old snapshots broke ties by seat. Only format 1 normalizes these ranks.
        game = play(
            Game(dict(stack=200, small=100, interval=0, bots=["normal"] * 3), 0)
        )
        state = game.snapshot()
        for seat, place in zip(state["seats"], [4, 2, 3, 0], strict=True):
            seat["rank"] = place
        payload = dict(version=version, game=state, spectate=False)
    elif version == 2:
        payload = json.loads(
            (Path(__file__).parent / "fixtures/v01.json").read_text(encoding="utf8")
        )["mid"]
    else:
        game = Game(CONFIG, 1)
        payload = dict(version=version, game=game.snapshot(), spectate=False)
        payload["progress"] = Progress.begin(game).snapshot()
    assert payload["version"] == version
    raw = json.dumps(payload)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(
            "create table saves(id text primary key, stamp integer, title text, state text)"
        )
        db.execute("insert into saves values('old',100,'旧牌局',?)", (raw,))

    async def run():
        store = Store(path)
        (old,) = store.saves()
        assert old["title"] == old["summary"] == "旧牌局"
        assert old["revision"] == 0 and not old["custom"]
        renamed = store.slots.rename("old", 0, "  过去的牌局 ♠  ")
        assert renamed["title"] == "过去的牌局 ♠" and renamed["stamp"] == 100
        store = Store(path)
        with store.db() as db:
            assert tuple(db.execute("select * from saves").fetchone()) == (
                "old",
                100,
                "旧牌局",
                raw,
            )
        s = Session(store)
        s.command(dict(op="load", id="old", version=s.version, revision=1))
        if version == 1:
            assert [seat.rank for seat in s.game.seats] == [2, 2, 2, 0]
            assert old["rank"] == renamed["rank"] == 2
            assert [v["rank"] for v in store.slots.result("old", 1)["seats"]] == [
                2,
                2,
                2,
                1,
            ]
        assert await s.save(s.version) == "old"
        assert store.resume("old")[0].snapshot() == s.game.snapshot()
        s.replace()
        (current,) = store.saves()
        assert current["title"] == renamed["title"] and current["revision"] == 2
        assert current["stamp"] > 100
        with store.db() as db:
            assert (
                json.loads(db.execute("select state from saves").fetchone()[0])[
                    "version"
                ]
                == 3
            )
        store.slots.delete("old", current["revision"])
        assert not Store(path).saves()
        with store.db() as db:
            assert not db.execute("select * from save_meta").fetchall()

    asyncio.run(run())


@pytest.mark.parametrize(
    "stamp", [None, "bad", b"\xff", float("inf"), 1.5, 2**63 - 1, -(2**63)]
)
def test_damaged_timestamp_is_repaired_only_on_overwrite(tmp_path, stamp):
    async def run():
        store = Store(tmp_path / "stamp.db")
        game = Game(CONFIG, 1)
        healthy = store.save(game, False)
        key = store.save(game, False)
        with store.db() as db:
            db.execute("update saves set stamp=? where id=?", (stamp, key))
        session = Session(store)
        async with client_for(session) as api:
            first, last = (await api.get("/api/saves")).json()
            assert first["id"] == healthy and first["stamp"] is not None
            assert last["id"] == key and last["stamp"] is None
            edit = await api.post(
                f"/api/saves/{key}/rename", json={"revision": 0, "title": "保留"}
            )
            assert edit.is_success and edit.json()["stamp"] is None
            loaded = await api.post(
                "/api/play",
                json={
                    "op": "load",
                    "version": session.version,
                    "id": key,
                    "revision": 1,
                },
            )
            assert loaded.is_success
            stale = session.slot
            assert stale.stamp == stamp
            before = int(time.time() * 1000)
            saved = await api.post(
                "/api/play", json={"op": "save", "version": session.version}
            )
            assert saved.is_success
            updated, other = (await api.get("/api/menu")).json()["saves"]
            assert (
                other == first and updated["id"] == key and updated["title"] == "保留"
            )
            assert before <= updated["stamp"] <= int(time.time() * 1000)
            with pytest.raises(SaveConflict):
                store.slots.write(game, False, slot=stale)
            assert store.saves() == [updated, first]
        session.replace()

    asyncio.run(run())


def test_list_actions_validate_identity_name_and_origin(tmp_path):
    async def run():
        store = Store(tmp_path / "api.db")
        s = Session(store)
        key = store.save(Game(CONFIG, 1), False)
        path = f"/api/saves/{key}/"
        load = dict(op="load", id=key, version=s.version, revision=0)
        async with client_for(s) as api:
            for name in [
                " ",
                "\ufeff",
                "\u200b \u200d",
                "月" * 41,
                "a\nb",
                "a\x00b",
                "a\u2028b",
                3,
            ]:
                result = await api.post(
                    path + "rename", json=dict(title=name, revision=0)
                )
                assert result.status_code == 400
            for bad in [
                {},
                {"revision": True},
                {"revision": -1},
                {"revision": "0"},
                {"revision": 0, "id": "fake"},
            ]:
                assert (await api.post(path + "delete", json=bad)).status_code == 400
            for revision in [None, False, -1, "0"]:
                assert (
                    await api.post("/api/play", json={**load, "revision": revision})
                ).status_code == 400
            denied = await api.post(
                path + "delete",
                json=dict(revision=0),
                headers={"origin": "https://example.org"},
            )
            assert denied.status_code == 403

            title = "<&>好" + "🂡" * 33 + "👩‍🎓"
            response = await api.post(
                path + "rename", json=dict(title=title, revision=0)
            )
            row = response.json()
            assert row["custom"] and row["title"] == title and row["revision"] == 1
            assert (await api.get("/api/saves")).json() == [row]
            for route, data in [
                (path + "rename", dict(title="晚到的操作", revision=0)),
                (path + "delete", dict(revision=0)),
                ("/api/play", load),
            ]:
                conflict = await api.post(route, json=data)
                assert (
                    conflict.status_code == 409
                    and conflict.json()["code"] == "save_conflict"
                )
            assert store.saves() == [row] and s.game is None
            assert (
                await api.post("/api/play", json={**load, "revision": 1})
            ).is_success
            # A delayed menu request cannot delete a newly active game.
            assert (
                await api.post(path + "delete", json=dict(revision=1))
            ).status_code == 409
            s.replace()
            assert (await api.post(path + "delete", json=dict(revision=1))).json() == {
                "ok": True
            }
            assert (
                await api.post(path + "delete", json=dict(revision=1))
            ).status_code == 409
            assert (
                await api.post(path + "rename", json=dict(revision=1, title="a"))
            ).status_code == 409
            assert (
                await api.post("/api/play", json={**load, "version": s.version})
            ).status_code == 409
            assert not store.saves()

    asyncio.run(run())


def test_multiple_writers_cannot_both_rename_same_revision(tmp_path):
    store = Store(tmp_path / "writers.db")
    key = store.save(Game(CONFIG, 1), False)

    def rename(index):
        try:
            return store.slots.rename(key, 0, f"桌 {index}")
        except SaveConflict:
            return None

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(rename, range(8)))
    assert results.count(None) == 7
    assert store.saves() == [row for row in results if row]


@pytest.mark.parametrize("delete", [True, False])
def test_concurrent_content_change_requires_an_explicit_fresh_save(tmp_path, delete):
    async def run():
        store = Store(tmp_path / "shared.db")
        s = Session(store)
        s.replace(Game(CONFIG, 1), new=True)
        key = await s.save(s.version)
        other = Store(store.path)
        other.slots.rename(key, 0, "改名无冲突")
        assert await s.save(s.version) == key
        assert store.saves()[0]["title"] == "改名无冲突"
        if delete:
            other.slots.delete(key, 2)
        else:
            _, slot = other.slots.open(key)
            other.slots.write(Game(CONFIG, 7), False, slot=slot)
        before = other.saves()
        stale = s.version
        with pytest.raises(SaveConflict):
            await s.save(stale)
        with pytest.raises(ValueError):
            await s.save(stale)
        assert other.saves() == before
        assert await s.save(s.version) != key
        assert len(store.saves()) == len(before) + 1
        if not delete:
            assert store.load(key)[0].snapshot() == Game(CONFIG, 7).snapshot()
        s.replace()

    asyncio.run(run())


def test_database_failure_rolls_back_whole_slot_without_losing_binding(tmp_path):
    async def run():
        store = Store(tmp_path / "rollback.db")
        s = Session(store)
        s.replace(Game(CONFIG, 1), new=True)
        key = await s.save(s.version)
        original = s.game.snapshot()
        with store.db() as db:
            db.execute(
                "create trigger broken before insert on save_meta begin select raise(abort,'io'); end"
            )
        s.command(dict(op="act", action="fold", version=s.version))
        assert s.game.done and s.state()["save_error"] == "自动保存失败，请手动保存"
        assert s.slot.id == key and store.journal.stats()["totals"]["hands"] == 1
        with pytest.raises(sqlite3.IntegrityError):
            await s.save(s.version)
        assert (
            store.load(key)[0].snapshot() == original
            and store.saves()[0]["revision"] == 0
        )
        with store.db() as db:
            db.execute("drop trigger broken")
        assert await s.save(s.version) == key
        assert not s.state()["save_error"]
        s.command(dict(op="star", version=s.version))
        s.replace()
        history = store.journal.recent()
        stats = store.journal.stats()
        assert history["items"] and stats["totals"]["hands"] == 1
        store.slots.delete(key, 1)
        assert store.journal.recent() == history and store.journal.stats() == stats
        assert store.journal.get(history["items"][0]["id"])

    asyncio.run(run())


@pytest.mark.parametrize("move,actor", [("call", 0), ("fold", None)])
def test_disconnected_pending_request_binds_after_model_action(tmp_path, move, actor):
    async def run():
        store = Store(tmp_path / "delayed.db")
        key = store.set_profile("offline", "http://localhost", "mock", "")
        entered, release = asyncio.Event(), asyncio.Event()

        async def choose(*_):
            entered.set()
            await release.wait()
            return move, 0

        s = Session(store, decide=choose, delay=lambda: 0)
        game = Game({**CONFIG, "bots": ["ai:" + key]}, 0)
        assert game.actor == 1
        old = store.save(game, False)
        s.command(dict(op="load", version=s.version, id=old))
        async with asyncio.timeout(3):
            with s.subscribe():
                await entered.wait()
                first = asyncio.create_task(s.save(s.version))
                await asyncio.sleep(0)
                first.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await first
                assert s.pending and store.load(old)[0].actor == 1
                joined = asyncio.create_task(s.save(s.version))
                release.set()
                assert await joined == old
                assert store.load(old)[0].actor == actor
                # A fold closes the hand. Auto and manual share this write.
                assert store.saves()[0]["revision"] == 1
                assert await s.save(s.version) == old
                assert len(store.saves()) == 1 and store.saves()[0]["revision"] == 2
        s.replace()

    asyncio.run(run())


def test_failed_load_and_untrusted_id_cannot_redirect_overwrite(tmp_path):
    async def run():
        store = Store(tmp_path / "invalid.db")
        s = Session(store)
        s.replace(Game(CONFIG, 1), new=True)
        own = await s.save(s.version)
        with store.db() as db:
            db.execute("insert into saves values('broken',1,null,'{')")
        assert len(store.saves()) == 2 and store.saves()[1]["title"] == "未命名存档"
        async with client_for(s) as api:
            invalid = await api.post(
                "/api/play", json=dict(op="load", id="broken", version=s.version)
            )
            assert invalid.status_code == 400
            s.command(dict(op="act", action="fold", version=s.version))
            saved = await api.post(
                "/api/play", json=dict(op="save", id="broken", version=s.version)
            )
            assert saved.is_success and store.load(own)[0].done
        with store.db() as db:
            assert (
                db.execute("select state from saves where id='broken'").fetchone()[0]
                == "{"
            )
        s.replace()

    asyncio.run(run())


def test_autosave_preferences_and_interval_survive_resume(tmp_path):
    async def run():
        store = Store(tmp_path / "prefs.db")
        store.effects(dict(speed=1.5))  # v0.2.2
        s = Session(store)
        async with client_for(s) as api:
            initial = (await api.get("/api/menu")).json()["effects"]
            assert initial["autosave"] and initial["save_interval"] == 1
            assert store.effects() == dict(speed=1.5)
            stale = await api.post(
                "/api/effects?instance=retired", json=dict(autosave=False)
            )
            assert stale.status_code == 409 and s.autosave
            assert store.effects() == dict(speed=1.5)
            for value in [0, 101, -1, 1.5, None, "2", True]:
                response = await api.post(
                    "/api/effects", json=dict(save_interval=value)
                )
                assert response.status_code == 400
            assert (
                await api.post("/api/effects", json=dict(autosave=0))
            ).status_code == 400
            assert (
                await api.post("/api/effects", json=dict(save_interval=2))
            ).is_success
            s.replace(Game(CONFIG, 1), new=True)
            s._act(("fold", 0))
            assert not store.saves() and s.state()["saved_hand"] is None
            s._next()
            s._act(("fold", 0))
            (row,) = store.saves()
            assert s.state()["saved_hand"] == 2 and row["revision"] == 0
            s.replace()
            named = store.slots.rename(row["id"], 0, "夜场")

        s = Session(Store(store.path))
        async with client_for(s) as api:
            assert s.autosave and s.save_interval == 2 and s.speed == 1.5
            s.command(dict(op="load", version=s.version, id=named["id"], revision=1))
            assert s.state()["saved_hand"] == 2 and store.saves() == [named]
            s._next()
            s._act(("fold", 0))
            assert store.saves() == [named]
            assert await s.save(s.version) == row["id"]
            assert s.state()["saved_hand"] == 3
            s._next()
            s._act(("fold", 0))
            (latest,) = store.saves()
            assert latest["title"] == "夜场" and latest["revision"] == 3
            assert store.load(row["id"])[0].hand == s.state()["saved_hand"] == 4
            assert (
                await api.post("/api/effects", json=dict(autosave=False))
            ).is_success
            s._next()
            s._act(("fold", 0))
            s._next()
            s._act(("fold", 0))
            assert store.saves() == [latest]
            s.replace()
            assert s.state()["saved_hand"] is None
        restarted = Session(Store(store.path))
        async with client_for(restarted):
            assert not restarted.autosave and restarted.save_interval == 2
            assert store.journal.stats()["totals"]["hands"] == 6

    asyncio.run(run())


@pytest.mark.parametrize("seed,rank", [(1, 2), (3, 1)])
def test_result_is_read_only_redacted_and_revision_checked(tmp_path, seed, rank):
    async def run():
        store = Store(tmp_path / "end.db")
        s = Session(store)
        async with client_for(s) as api:
            s.save_interval = 100
            g = Game({**CONFIG, "stack": 200}, seed)
            s.replace(g, new=True)
            s.command(dict(op="act", action="allin", version=s.version))
            (row,) = store.saves()
            assert row["rank"] == rank and row["revision"] == 0
            path = f"/api/saves/{row['id']}/result"
            hidden = (await api.get("/api/menu")).json()
            assert (
                hidden["state"]["game"]["runout"]
                and not hidden["state"]["game"]["over"]
            )
            assert hidden["state"]["saved_hand"] is None
            assert hidden["saves"] == (await api.get("/api/saves")).json() == []
            assert (await api.get(path, params=dict(revision=0))).status_code == 409
            # Leaving before the last street cannot discard a completed tournament.
            s.command(dict(op="menu", version=s.version))
            stats = store.journal.stats()
            assert stats["totals"]["finished"] == 1 and stats["totals"]["hands"] == 1
            assert (await api.get(path)).status_code == 400
            assert (await api.get(path, params=dict(revision=-1))).status_code == 400
            assert (
                await api.get(path, headers={"origin": "https://example.org"})
            ).status_code == 403
            listed = (await api.get("/api/saves")).json()
            assert listed == [row]
            renamed = store.slots.rename(row["id"], 0, "冠军桌")
            assert renamed["rank"] == rank
            stale = await api.get(path, params=dict(revision=0))
            assert stale.status_code == 409 and stale.json()["code"] == "save_conflict"
            before = s.state()
            for _ in range(3):
                result = await api.get(path, params=dict(revision=1))
                assert result.json() == {
                    "hand": 1,
                    "seats": [
                        {"name": "你", "rank": rank},
                        {"name": g.seats[1].name, "rank": 3 - rank},
                    ],
                }
            assert s.state() == before and s.game is None and s.task is None
            assert store.journal.stats() == stats and store.saves() == [renamed]
            store.slots.delete(row["id"], 1)
            assert (await api.get(path, params=dict(revision=1))).status_code == 409
            assert store.saves() == [] and store.journal.stats() == stats

    asyncio.run(run())


def test_bust_watch_restore_and_fast_finish_share_one_slot(tmp_path):
    async def run():
        store = Store(tmp_path / "watch.db")
        s = Session(store, delay=lambda: 0)
        s.save_interval = 100
        g = Game(dict(stack=2000, small=100, interval=1, bots=["normal"] * 2), 2)
        s.replace(g, new=True)
        for move in ["allin", "call", "fold"]:
            s._act((move, 0))
        s.command(dict(op="skip", version=s.version))
        (bust,) = store.saves()
        key = bust["id"]
        assert g.seats[0].rank == 3 and bust["rank"] is None
        assert store.load(key)[1] is False
        with pytest.raises(ValueError, match="尚未结束"):
            store.slots.result(key, bust["revision"])
        stats = store.journal.stats()
        assert stats["totals"]["finished"] == 1
        s.replace()
        store.slots.rename(key, 0, "继续观战")
        s.command(dict(op="load", id=key, revision=1, version=s.version))
        s.command(dict(op="watch", version=s.version))
        s.save_interval = 1
        s._next()
        s._act(("fold", 0))
        assert store.load(key)[1] is True and store.saves()[0]["rank"] is None
        s.replace()
        s.command(dict(op="load", id=key, version=s.version))
        assert s.spectate and not s.fast and s.game.hand == 2
        with s.subscribe():
            s.command(dict(op="fast", version=s.version))
            await asyncio.wait_for(s.task, 5)
        (finish,) = store.saves()
        assert finish["title"] == "继续观战" and finish["revision"] == 3
        assert finish["rank"] == 3 and finish["id"] == key
        assert store.load(key)[0].snapshot() == s.game.snapshot()
        assert store.slots.result(key, 3)["hand"] == s.game.hand
        assert store.journal.stats() == stats
        s.replace()

    asyncio.run(run())


@pytest.mark.parametrize("bound", [False, True])
def test_disabling_autosave_only_finishes_an_existing_slot(tmp_path, bound):
    async def run():
        store = Store(tmp_path / "disabled.db")
        s = Session(store)
        s.autosave = False
        s.replace(Game({**CONFIG, "stack": 200}, 1), new=True)
        if bound:
            key = await s.save(s.version)
        s._act(("allin", 0))
        s.command(dict(op="skip", version=s.version))
        if bound:
            (final,) = store.saves()
            assert final["id"] == key and final["rank"] == 2
        else:
            assert store.saves() == []
        s.replace()

    asyncio.run(run())


def test_automatic_conflict_never_recreates_deleted_progress(tmp_path):
    async def run():
        store = Store(tmp_path / "conflict.db")
        s = Session(store)
        s.replace(Game(CONFIG, 1), new=True)
        key = await s.save(s.version)
        Store(store.path).slots.delete(key, 0)
        stale = s.version
        s._act(("fold", 0))
        with pytest.raises(ValueError):
            await s.save(stale)
        s._next()
        s._act(("fold", 0))
        assert not store.saves() and s.state()["saved_hand"] is None
        assert "新建存档" in s.state()["save_error"]
        fresh = await s.save(s.version)
        assert fresh != key and not s.state()["save_error"]
        s._next()
        s._act(("fold", 0))
        (recent,) = store.saves()
        assert recent["id"] == fresh and recent["revision"] == 1
        s.replace()

    asyncio.run(run())


def test_failed_first_autosave_retries_only_on_a_new_settlement(tmp_path):
    async def run():
        store = Store(tmp_path / "failure.db")
        s = Session(store)
        s.replace(Game(CONFIG, 1), new=True)
        with store.db() as db:
            db.execute(
                "create trigger broken before insert on save_meta begin select raise(abort,'private'); end"
            )
        s._act(("fold", 0))
        assert s.game.done and s.state()["save_error"] == "自动保存失败，请手动保存"
        assert not store.saves() and s.slot is None and s.saved_hand is None
        with store.db() as db:
            db.execute("drop trigger broken")
        s.command(dict(op="star", version=s.version))
        s._publish(None)
        s._next()
        assert not store.saves() and s.state()["save_error"]
        s._act(("fold", 0))
        (row,) = store.saves()
        assert not s.state()["save_error"] and s.saved_hand == 2
        assert row["revision"] == 0 and store.resume(row["id"])[2].closed == 2
        assert store.journal.stats()["totals"]["hands"] == 2
        s.replace()

    asyncio.run(run())


def test_legacy_metadata_upgrade_skips_invalid_rows_without_rewriting_saves(tmp_path):
    path = tmp_path / "old.db"
    g = play(Game({**CONFIG, "stack": 200}, 3))
    final = dict(version=2, game=g.snapshot(), spectate=False)
    with closing(sqlite3.connect(path)) as db, db:
        db.executescript("""
            create table saves(id text primary key, stamp integer, title text, state text);
            create table save_meta(id text primary key, name text, revision integer not null);
            insert into save_meta values('0','旧冠军',4);
        """)
        samples = [
            json.dumps(final),
            json.dumps({**final, "version": 99}),
            "{}",
            "{",
            b"\xff",
        ]
        db.executemany(
            "insert into saves values(?,42,'旧局',?)",
            [(str(i), raw) for i, raw in enumerate(samples)],
        )
    for _ in range(2):
        store = Store(path)
        rows = sorted(store.saves(), key=lambda r: r["id"])
        assert rows[0]["title"] == "旧冠军" and rows[0]["revision"] == 4
        assert [r["rank"] for r in rows] == [1, None, None, None, None]
        assert store.slots.result("0", 4)["seats"][0]["rank"] == 1
        for row in rows[1:]:
            with pytest.raises(ValueError):
                store.slots.result(row["id"], 0)
        with store.db() as db:
            assert [
                r[0] for r in db.execute("select state from saves order by id")
            ] == samples


def test_damaged_text_is_local_to_one_save_label(tmp_path):
    store = Store(tmp_path / "labels.db")
    game = Game(CONFIG, 1)
    first, second = store.save(game, False), store.save(game, False)
    store.slots.rename(first, 0, "周末杯")
    with store.db() as db:
        db.execute("update saves set title=cast(x'ff' as text) where id=?", (second,))
        db.execute(
            "update save_meta set name=cast(x'fe' as text) where id=?", (second,)
        )
    rows = {row["id"]: row for row in store.saves()}
    assert rows[first]["title"] == "周末杯" and rows[first]["custom"]
    assert rows[second]["title"] == "未命名存档" and not rows[second]["custom"]
    assert store.load(second)[0].snapshot() == game.snapshot()
    assert store.slots.rename(second, 0, "练习")["title"] == "练习"


def test_save_position_within_knockout_hand_and_spectator_choice(tmp_path):
    async def run():
        store = Store(tmp_path / "decision.db")
        s = Session(store, delay=lambda: 60)
        s.autosave = False
        s.replace(
            Game(dict(stack=2000, small=100, interval=1, bots=["normal"] * 2), 2),
            new=True,
        )
        with s.subscribe() as q:
            assert not q.get_nowait()["saved_current"]
            version = s.version
            key = await s.save(version)
            update = q.get_nowait()
            assert update["saved_current"] and update["version"] == version
            assert "cues" not in update
            for move in ["allin", "call", "fold"]:
                s._act((move, 0))
            assert not s.state()["saved_current"]
            s.command(dict(op="skip", version=s.version))
            assert s.state()["saved_hand"] == s.game.hand == 1
            assert not s.state()["saved_current"] and not store.load(key)[0].done
            assert await s.save(s.version) == key and s.state()["saved_current"]
            assert store.load(key)[0].done and not store.load(key)[1]
            s.command(dict(op="watch", version=s.version))
            assert not s.state()["saved_current"]
            assert await s.save(s.version) == key and store.load(key)[1]
            assert len(store.saves()) == 1 and s.state()["saved_current"]
            s.replace()

    asyncio.run(run())
