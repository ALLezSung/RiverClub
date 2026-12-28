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
        s.command(dict(op="act", action="fold", version=s.version))
        with store.db() as db:
            db.execute(
                "create trigger broken before insert on save_meta begin select raise(abort,'io'); end"
            )
        with pytest.raises(sqlite3.IntegrityError):
            await s.save(s.version)
        assert (
            store.load(key)[0].snapshot() == original
            and store.saves()[0]["revision"] == 0
        )
        with store.db() as db:
            db.execute("drop trigger broken")
        assert await s.save(s.version) == key
        s.command(dict(op="star", version=s.version))
        s.replace()
        history = store.journal.recent()
        stats = store.journal.stats()
        assert history["items"] and stats["totals"]["hands"] == 1
        store.slots.delete(key, 1)
        assert store.journal.recent() == history and store.journal.stats() == stats
        assert store.journal.get(history["items"][0]["id"])

    asyncio.run(run())


def test_disconnected_pending_request_binds_after_model_action(tmp_path):
    async def run():
        store = Store(tmp_path / "delayed.db")
        key = store.set_profile("offline", "http://localhost", "mock", "")
        entered, release = asyncio.Event(), asyncio.Event()

        async def choose(*_):
            entered.set()
            await release.wait()
            return "call", 0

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
                assert store.load(old)[0].actor == 0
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
