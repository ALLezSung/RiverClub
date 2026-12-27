"""A failed commit must leave a playable, saveable hand, including forced blinds."""

import asyncio
import sqlite3
from copy import deepcopy

import pytest
from httpx import ASGITransport, AsyncClient

from backend.poker.api import create_app
from backend.poker.engine import Game
from backend.poker.session import AccountingError, Session
from backend.poker.storage import Store
from backend.poker.tournament import Progress


def heads_up(seed=1):
    return Game(dict(small=100, stack=200, bots=["normal"], interval=1), seed)


def busy(*args):
    raise sqlite3.OperationalError("busy")


@pytest.mark.parametrize("blinds", [False, True])
def test_failed_journal_restores_previous_position(tmp_path, monkeypatch, blinds):
    async def run():
        session = Session(Store(tmp_path / "temp.db"))
        game = heads_up()
        session.replace(game, new=True)
        assert game.actor == 0
        cmd = dict(op="act", action="allin")
        if blinds:
            session.command(dict(op="act", action="fold", version=session.version))
            session.command(dict(op="star", version=session.version))
            assert game.done and session.starred
            cmd = dict(op="next")
        snapshot = game.snapshot()
        prior = deepcopy(session.response())
        saved = session.progress.snapshot()
        cmd["version"] = session.version
        with monkeypatch.context() as patch:
            patch.setattr(session.store.journal, "record", busy)
            with pytest.raises(AccountingError):
                session.command(cmd)
        assert session.response() == prior
        assert game.snapshot() == snapshot and session.game is game
        assert session.progress.snapshot() == saved
        assert session.store.journal.stats()["totals"]["hands"] == int(blinds)
        slot = await session.save(session.version)
        assert session.store.resume(slot)[0].snapshot() == snapshot
        session.command(cmd)
        assert session.game.done and session.feed.reveal == 0
        assert session.store.journal.stats()["totals"]["hands"] == 1 + int(blinds)
        assert not session.starred
        session.replace()

    asyncio.run(run())


def test_inconsistent_progress_is_not_persisted(tmp_path):
    game = heads_up()
    progress = Progress.begin(game)
    game.act("fold")
    store = Store(tmp_path / "temp.db")
    with pytest.raises(ValueError):
        store.save(game, False, progress)
    assert not store.saves()


def test_retry_bot_write_never_reissues_model_request(tmp_path, monkeypatch):
    async def run():
        store = Store(tmp_path / "temp.db")
        key = store.set_profile("sim", "http://localhost", "mock", "")
        requests = []
        attempts = []
        write = store.journal.record

        def flaky(*args):
            attempts.append(args[0])
            if len(attempts) == 1:
                busy()
            return write(*args)

        async def choose(*args):
            requests.append(1)
            return "fold", 0

        monkeypatch.setattr(store.journal, "record", flaky)
        session = Session(store, decide=choose, delay=lambda: 0)
        game = next(g for g in map(heads_up, range(10)) if g.actor == 1)
        game.settings["bots"][0] = game.seats[1].mode = "ai:" + key
        session.game = game
        session.progress = Progress.begin(game)
        bot = asyncio.create_task(session.bot())
        slot = await asyncio.wait_for(session.save(session.version), 2)
        await bot
        assert len(requests) == len(store.saves()) == 1
        assert attempts == [session.progress.hand_key] * 2
        assert store.journal.stats()["totals"]["hands"] == 1
        assert store.resume(slot)[0].snapshot() == game.snapshot()

    asyncio.run(run())


def test_delayed_skip_is_hand_scoped_and_idempotent(tmp_path):
    async def run():
        s = Session(Store(tmp_path / "temp.db"))
        async with AsyncClient(
            transport=ASGITransport(app=create_app(s)), base_url="http://localhost"
        ) as api:
            s.replace(heads_up(), new=True)
            earlier = s.version
            s._act(("call", 0))
            payload = dict(op="skip", hand=s.game.hand, version=s.version)
            snap = s.game.snapshot()
            for _ in range(2):
                s.report(s.feed.step(s.game))
            for patch in [
                dict(hand=True),
                dict(hand=2),
                dict(version=earlier),
                dict(version=s.epoch + "-9999"),
            ]:
                assert (
                    await api.post("/api/play", json={**payload, **patch})
                ).status_code == 400
            assert s.feed.reveal == 2
            response = await api.post("/api/play", json=payload)
            assert response.status_code == 200 and response.json()["cues"] == [
                {"kind": "skip"}
            ]
            revised = s.version
            response = await api.post("/api/play", json=payload)
            assert response.status_code == 200 and not response.json().get("cues")
            assert s.version == revised and s.game.snapshot() == snap
            assert s.store.journal.stats()["totals"]["hands"] == 1
            s.replace(heads_up(), new=True)
            s._act(("call", 0))
            assert (await api.post("/api/play", json=payload)).status_code == 400
            assert s.feed.reveal == 0
            s.replace()

    asyncio.run(run())
