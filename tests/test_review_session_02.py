"""Recovery and ordering invariants across real session and HTTP interfaces."""

import asyncio
import sqlite3
from contextlib import asynccontextmanager

import pytest
from httpx import ASGITransport, AsyncClient

from backend.poker.api import create_app
from backend.poker.engine import Game
from backend.poker.session import Session
from backend.poker.storage import Store

CONFIG = dict(stack=20000, small=100, interval=20, bots=["normal"], styles=["nit"])


@asynccontextmanager
async def client_for(session):
    async with AsyncClient(
        transport=ASGITransport(app=create_app(session)), base_url="http://localhost"
    ) as client:
        yield client


@pytest.mark.parametrize("burst", ["effects", "game"])
def test_slow_window_keeps_both_streams_without_replaying_a_gap(tmp_path, burst):
    async def exercise():
        session = Session(Store(tmp_path / "slow.db"))
        with session.subscribe() as q:
            q.get_nowait()

            def send_effects(revision):
                session.broadcast(
                    dict(
                        effects={"volume": revision},
                        effects_revision=revision,
                        instance=session.instance,
                    )
                )

            def send_game():
                session.report([dict(kind="turn")])

            send_game()
            send_effects(1)
            for index in range(2, 48):
                if burst == "game":
                    send_game()
                else:
                    send_effects(index)
            assert q.qsize() <= 8
            received = []
            while not q.empty():
                received.append(await q.get())
            games = [row for row in received if "game" in row]
            options = [row for row in received if "effects" in row]
            assert games and games[-1]["version"] == session.version
            assert options and options[-1]["effects_revision"] == (
                47 if burst == "effects" else 1
            )
            assert not games[0].get("cues")
            session.report([dict(kind="turn")])
            assert (await q.get())["cues"] == [dict(kind="turn")]
        assert not session.clients

    asyncio.run(exercise())


def test_concurrent_windows_can_join_same_pending_save(tmp_path):
    async def exercise():
        store = Store(tmp_path / "save.db")
        ident = store.set_profile("model", "http://localhost", "foo", "")
        entered = asyncio.Event()
        finish = asyncio.Event()
        decisions = []

        async def model(profile, view):
            decisions.append(view["actor"])
            entered.set()
            await finish.wait()
            return ("call", 0)

        session = Session(store, decide=model, delay=lambda: 0)
        game = next(
            g
            for g in (Game({**CONFIG, "bots": ["ai:" + ident]}, n) for n in range(50))
            if g.actor == 1
        )
        session.replace(game)
        version = session.version
        with session.subscribe():
            async with asyncio.timeout(2):
                await entered.wait()
                first = asyncio.create_task(session.save(version))
                await asyncio.sleep(0)
                assert session.version != version and session.state()["saving"]
                second = asyncio.create_task(session.save(version))
                current = asyncio.create_task(session.save(session.version))
                with pytest.raises(ValueError):
                    await session.save("stale")
                await asyncio.sleep(0)
                finish.set()
                ids = await asyncio.gather(
                    first, second, current, return_exceptions=True
                )
                assert ids[0] == ids[1] == ids[2] == store.saves()[0]["id"]
                assert len(store.saves()) == len(decisions) == 1
                assert store.load(ids[0])[0].actor == 0
                with pytest.raises(ValueError):
                    await session.save(version)
        session.replace()

    asyncio.run(exercise())


def test_finished_fast_tournament_can_be_saved_and_restored(tmp_path):
    async def exercise():
        store = Store(tmp_path / "finish.db")
        session = Session(store, delay=lambda: 0)
        game = Game(dict(stack=2000, small=100, interval=1, bots=["normal"] * 2), 2)
        session.replace(game, new=True)
        for move in ["allin", "call", "fold"]:
            session._act((move, 0))
        session.command(dict(op="skip", version=session.version))
        assert game.seats[0].rank == 3
        with session.subscribe():
            session.command(dict(op="fast", version=session.version))
            with pytest.raises(ValueError):
                await session.save(session.version)
            await asyncio.wait_for(session.task, 5)
        assert len(game.alive()) == 1
        saved = await session.save(session.version)
        restored, watch, progress = store.resume(saved)
        assert (
            watch
            and restored.snapshot() == game.snapshot()
            and progress.closed == game.hand
        )
        assert store.journal.stats()["totals"]["hands"] == 1
        session.replace()

    asyncio.run(exercise())


@pytest.mark.parametrize("raw", ["{", '{"schema":1}', '{"schema":27}'])
def test_invalid_career_is_preserved_until_an_explicit_compatible_reset(tmp_path, raw):
    async def exercise():
        store = Store(tmp_path / "guard.db")
        with store.db() as db:
            db.execute("insert into career values(1,?)", (raw,))
        session = Session(store)
        async with client_for(session) as client:
            read = await client.get("/api/career")
            reset = {"confirm": "清空损坏统计"}
            normal = {"confirm": "清空统计"}
            path = "/api/career/clear"
            assert (await client.post(path, json=normal)).is_error
            if "27" in raw:
                assert "code" not in read.json()
                assert (await client.post(path, json=reset)).is_error
            else:
                assert read.json()["code"] == "damaged_career"
                game = Game({**CONFIG, "stack": 200}, 1)
                session.replace(game)
                version = session.version
                response = await client.post(
                    "/api/play", json=dict(op="act", action="call", version=version)
                )
                assert "玩家档案" in response.json()["detail"]
                assert not game.done and session.version == version
                assert (await client.post(path, json=reset)).is_error
                assert (
                    await client.post(
                        "/api/play", json=dict(op="save", version=version)
                    )
                ).is_success
                session.replace()
            with store.db() as db:
                assert db.execute("select value from career").fetchone()[0] == raw
            if "27" not in raw:
                assert (await client.post(path, json=reset)).is_success
                identifier = store.saves()[0]["id"]
                session.replace(*store.resume(identifier))
                session.command(dict(op="act", action="call", version=session.version))
                session.replace()
                assert (await client.post(path, json=reset)).is_error
                assert store.journal.stats()["totals"]["hands"] == 1

    asyncio.run(exercise())


def test_stale_settings_cannot_restore_an_old_model_choice(tmp_path):
    async def exercise():
        store = Store(tmp_path / "preferences.db")
        ident = store.set_profile("offline", "http://localhost", "demo", "")
        old = {**CONFIG, "bots": ["ai:" + ident]}
        store.settings(old)
        s = Session(store)
        async with client_for(s) as client:
            a = (await client.get("/api/settings")).json()
            assert a["settings"] == old
            # Older clients without a precondition remain compatible.
            assert (await client.post("/api/settings", json=CONFIG)).json() == CONFIG
            stale = await client.post(
                "/api/settings",
                json={**old, "stack": 5000},
                params={"expected": a["settings_version"]},
            )
            assert stale.status_code == 409
            assert store.settings() == CONFIG
            current = (await client.get("/api/settings")).json()
            ok = await client.post(
                "/api/settings",
                json={**CONFIG, "stack": 9000},
                params={"expected": current["settings_version"]},
            )
            assert ok.status_code == 200 and store.settings()["stack"] == 9000

    asyncio.run(exercise())


def test_new_game_commits_only_the_validated_current_draft(tmp_path, monkeypatch):
    async def exercise():
        store = Store(tmp_path / "preferences.db")
        session = Session(store)
        async with client_for(session) as client:
            draft = (await client.get("/api/settings")).json()
            version = session.version
            payload = dict(
                op="new",
                settings=CONFIG,
                version=version,
                settings_version=draft["settings_version"],
            )
            for invalid in (None, False, [], 17):
                reply = await client.post(
                    "/api/play", json=dict(payload, settings_version=invalid)
                )
                assert reply.status_code == 400
            assert session.game is None and store.settings() is None
            changed = dict(CONFIG, stack=9000)
            store.settings(changed)
            assert (await client.post("/api/play", json=payload)).status_code == 409
            assert store.settings() == changed and session.game is None
            assert session.version == version

            fresh = (await client.get("/api/settings")).json()
            payload["settings_version"] = fresh["settings_version"]

            def unavailable(*args, **kwargs):
                raise sqlite3.OperationalError("private")

            with monkeypatch.context() as failed:
                failed.setattr(store, "settings", unavailable)
                reply = await client.post("/api/play", json=payload)
                assert reply.status_code == 503 and "private" not in reply.text
            assert session.version == version and session.game is None
            assert store.settings() == changed
            assert (await client.post("/api/play", json=payload)).status_code == 200
            game = session.game
            assert game.settings == store.settings() == CONFIG
            assert (await client.post("/api/play", json=payload)).status_code == 400
            assert session.game is game and store.settings() == CONFIG
            session.replace()

    asyncio.run(exercise())


@pytest.mark.parametrize(
    "url",
    [
        "https://localhost:100000/v1",
        "https://example.org:wrong",
        "https://ex ample.org",
        "http://localhost\\@example.org",
    ],
)
def test_invalid_profile_is_not_persisted(tmp_path, url):
    async def exercise():
        store = Store(tmp_path / "model.db")
        async with client_for(Session(store)) as client:
            response = await client.post(
                "/api/profiles",
                json={
                    "name": "test",
                    "url": url,
                    "model": "fake",
                    "key": "do-not-show",
                },
            )
            assert response.status_code == 400
            assert "do-not-show" not in response.text
            assert not store.profiles()

    asyncio.run(exercise())


def test_delayed_seat_request_cannot_reveal_a_future_result(tmp_path):
    async def exercise():
        s = Session(Store(tmp_path / "seat.db"))
        async with client_for(s) as client:
            s.replace(Game({**CONFIG, "stack": 200}, 1), new=True)
            assert s.game.actor == 0
            s._act(("call", 0))
            query = dict(epoch=s.epoch, revision=s.revision)
            response = await client.get("/api/seats/1", params=query)
            assert response.json()["win_rate"] is None
            s.command(dict(op="skip", version=s.version))
            late = await client.get("/api/seats/1", params=query)
            assert late.status_code == 409
            assert "win_rate" not in late.text and "chips" not in late.text
            query["revision"] = s.revision
            current = (await client.get("/api/seats/1", params=query)).json()
            assert current["win_rate"] is not None
            assert set(current) == {"win_rate", "average", "chips", "depth"}
            s.replace()

    asyncio.run(exercise())


@pytest.mark.parametrize(
    "content",
    [
        '{"action":"fold","action":"call"}',
        '{"action":"raise","to":800,"to":20000}',
        '{"action":"raise","to":true}',
        '{"action":"raise","to":1.5}',
        '{"action":"call","to":0}',
        '{"action":"check","note":"go"}',
        "[]",
        "null",
        "42",
    ],
)
def test_ambiguous_model_actions_do_not_select_a_bet(content):
    from backend.poker.agents.model import parse_action

    with pytest.raises(ValueError):
        parse_action(content)


def test_invalid_model_message_reaches_legal_fallback(tmp_path):
    from backend.poker.agents.model import parse_action

    assert parse_action('{"action":"raise","to":1120}') == ("raise", 1120)

    async def exercise():
        store = Store(tmp_path / "fallback.db")
        config = store.set_profile("local", "http://localhost", "mock", "")

        async def ambiguous(*args):
            return parse_action('{"action":"fold","action":"allin"}')

        s = Session(store, decide=ambiguous, delay=lambda: 0)
        for first in [0, 1]:
            game = next(
                g
                for g in (
                    Game({**CONFIG, "bots": ["ai:" + config]}, i) for i in range(20)
                )
                if g.actor == first
            )
            s.replace(game, new=True)
            if first == 0:
                s._act(("call", 0))
            await s.bot()
            assert game.events[-1][2] == ("Check" if first == 0 else "Fold")
            assert "已自动" in s.notice
            s.replace()

    asyncio.run(exercise())


def test_fast_model_failure_stays_private_until_action_is_published(tmp_path):
    async def exercise():
        store = Store(tmp_path / "decision.db")
        ident = store.set_profile("model", "http://localhost", "stub", "")
        failed = asyncio.Event()

        async def offline(*_):
            failed.set()
            raise ValueError("unavailable")

        session = Session(store, decide=offline, delay=lambda: 0.15)
        g = Game({**CONFIG, "bots": ["ai:" + ident]}, 0)
        session.replace(g)
        async with asyncio.timeout(3):
            with session.subscribe() as queue:
                initial = await queue.get()
                await failed.wait()
                await asyncio.sleep(0.035)
                assert g.actor == 1 and queue.empty()
                with session.subscribe() as reconnect:
                    assert await reconnect.get() == initial
                save = asyncio.create_task(session.save(session.version))
                staging = await queue.get()
                assert staging["saving"] and not staging["notice"]
                committed = await queue.get()
                assert "已自动" in committed["notice"]
                assert g.events[-1][2] == "Fold" and not committed["saving"]
                await save
        session.replace()

    asyncio.run(exercise())


def test_idle_session_waits_for_an_action_or_a_subscriber(tmp_path, monkeypatch):
    async def exercise():
        from .test_career import table

        original = asyncio.sleep
        sleeps = []

        async def record(delay):
            sleeps.append(delay)
            await original(delay)

        s = Session(Store(tmp_path / "idle.db"), delay=lambda: 0)
        g = table(2)
        assert g.actor == 0
        monkeypatch.setattr(asyncio, "sleep", record)
        s.replace(g)
        await original(0)
        with s.subscribe():
            await original(0)
            s.command(dict(op="act", action="fold", version=s.version))
            await original(0)
            assert g.done and not sleeps
        s.command(dict(op="next", version=s.version))
        await original(0)
        assert g.actor == 1 and not sleeps
        with s.subscribe():
            await original(0)
            assert sleeps and not s.task.done()
        s.replace()

    asyncio.run(exercise())


def test_last_spectator_disconnect_pauses_automatic_deal(tmp_path):
    async def exercise():
        store = Store(tmp_path / "watch.db")
        s = Session(store, delay=lambda: 30)
        g = Game(dict(stack=2000, small=100, interval=1, bots=["normal"] * 2), 2)
        s.replace(g, new=True)
        for move in ("allin", "call", "fold"):
            s._act((move, 0))
        s.command(dict(op="skip", version=s.version))
        s.command(dict(op="watch", version=s.version))
        assert g.done and g.seats[0].rank
        version = s.version
        # Speed up the payout clock, then close the window inside the wait.
        s.speed = 100
        with s.subscribe():
            await asyncio.sleep(0)
        await asyncio.sleep(0.18)
        assert s.version == version and g.hand == 1
        with s.subscribe() as queue:
            async with asyncio.timeout(1):
                while g.hand == 1:
                    await queue.get()
            assert g.hand == 2 and s.version != version
            ident = await s.save(s.version)
            assert store.resume(ident)[1] is True
            # A hand observed after the player busted cannot resume as playable.
            import json

            with store.db() as db:
                payload = json.loads(
                    db.execute(
                        "select state from saves where id=?", (ident,)
                    ).fetchone()[0]
                )
                payload["spectate"] = False
                db.execute(
                    "update saves set state=? where id=?", (json.dumps(payload), ident)
                )
            with pytest.raises(ValueError):
                store.resume(ident)
        s.replace()

    asyncio.run(exercise())


def test_exit_confirmation_can_cross_a_bots_move_but_not_player_input(tmp_path):
    async def exercise():
        s = Session(Store(tmp_path / "exit.db"))
        game = next(g for g in (Game(CONFIG, i) for i in range(20)) if g.actor == 1)
        s.replace(game, new=True)
        exit_command = dict(op="menu", version=s.version, hand=game.hand)
        s._act(("call", 0))
        assert game.actor == 0
        with pytest.raises(ValueError):
            s.command({**exit_command, "hand": 2})
        with pytest.raises(ValueError):
            s.command(
                dict(op="act", version=exit_command["version"], hand=1, action="check")
            )
        s.command(dict(op="act", version=s.version, action="check"))
        with pytest.raises(ValueError):
            s.command(exit_command)
        second = next(g for g in (Game(CONFIG, i) for i in range(20)) if g.actor == 1)
        s.replace(second, new=True)
        with pytest.raises(ValueError):
            s.command(exit_command)
        current = dict(op="menu", version=s.version, hand=second.hand)
        s._act(("call", 0))
        s.command(current)
        assert s.game is None

    asyncio.run(exercise())


def test_failed_favorite_lookup_keeps_live_task_and_can_retry(tmp_path, monkeypatch):
    async def exercise():
        store = Store(tmp_path / "replace.db")
        ended = Game({**CONFIG, "stack": 200}, 1)
        ended.act("call", 0)
        sid = store.save(ended, False)
        session = Session(store)
        game = Game(CONFIG, 1)
        session.replace(game)
        original = session.task
        version = session.version

        def unavailable(_):
            raise sqlite3.OperationalError("private diagnostic")

        async with client_for(session) as client:
            with session.subscribe() as queue:
                queue.get_nowait()
                cmd = dict(op="load", id=sid, version=version)
                with monkeypatch.context() as fail:
                    fail.setattr(store.journal, "exists", unavailable)
                    response = await client.post("/api/play", json=cmd)
                assert response.status_code == 503 and "private" not in response.text
                assert session.version == version and queue.empty()
                assert session.game is game and session.task is original
                assert not original.done() and not original.cancelling()
                response = await client.post("/api/play", json=cmd)
                assert response.status_code == 200 and session.game.done
                assert session.game.snapshot() == ended.snapshot()
                assert session.version != version and queue.qsize() == 1
        session.replace()

    asyncio.run(exercise())


@pytest.mark.parametrize("corrupt", ["{", '{"speed":3}', "null", "{}"])
def test_bad_preferences_do_not_block_saves_or_get_overwritten_at_launch(
    tmp_path, corrupt
):
    async def exercise():
        store = Store(tmp_path / "preferences.db")
        sid = store.save(Game(CONFIG, 1), False)
        with store.db() as db:
            db.executemany(
                "insert into preferences values(?,?)", [(1, corrupt), (2, corrupt)]
            )
        session = Session(store)
        async with client_for(session) as client:
            menu = (await client.get("/api/menu")).json()
            assert menu["effects"]["speed"] == 1 and menu["settings"] is None
            assert menu["saves"][0]["id"] == sid
            snapshot = (await client.get("/api/settings")).json()
            response = await client.post(
                "/api/play", json=dict(op="new", version=session.version)
            )
            assert response.status_code == 200
            with store.db() as db:
                assert [r[0] for r in db.execute("select config from preferences")] == [
                    corrupt,
                    corrupt,
                ]
            session.replace()
            assert (
                await client.post(
                    "/api/settings",
                    params={"expected": snapshot["settings_version"]},
                    json=CONFIG,
                )
            ).status_code == 200
            assert (
                await client.post("/api/effects", json={"speed": 1.5})
            ).status_code == 200
            assert store.settings() == CONFIG and store.effects()["speed"] == 1.5
            assert (
                await client.post(
                    "/api/play", json=dict(op="load", version=session.version, id=sid)
                )
            ).status_code == 200
        session.replace()

    asyncio.run(exercise())


def test_accounting_http_failure_describes_rollback_and_allows_retry(
    tmp_path, monkeypatch
):
    async def exercise():
        store = Store(tmp_path / "accounting.db")
        session = Session(store)
        game = Game({**CONFIG, "stack": 200}, 1)
        session.replace(game)
        version = session.version
        before = game.snapshot()

        def fail(*_):
            raise sqlite3.OperationalError("restricted diagnostic")

        async with client_for(session) as client:
            cmd = dict(op="act", action="call", version=version)
            with monkeypatch.context() as patch:
                patch.setattr(store.journal, "record", fail)
                response = await client.post("/api/play", json=cmd)
            assert response.status_code == 503
            assert (
                "统计未能写入" in response.json()["detail"]
                and "restricted" not in response.text
            )
            assert session.version == version and game.snapshot() == before
            assert (await client.post("/api/play", json=cmd)).status_code == 200
            assert store.journal.stats()["totals"]["hands"] == 1
        session.replace()

    asyncio.run(exercise())
