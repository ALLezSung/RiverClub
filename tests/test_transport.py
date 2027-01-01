import asyncio
import time

import httpx
import pytest
from httpx import ASGITransport, AsyncClient

from backend.poker import updates
from backend.poker.api import APP_VERSION, create_app
from backend.poker.engine import Game
from backend.poker.session import Session
from backend.poker.storage import Store


@pytest.mark.parametrize("target", ["Windows-x64", "macOS-arm64", "macOS-x64"])
def test_release_direct_download_and_fallback(target):
    tag = "v0.10.0"
    name = f"River-Club-{tag}-{target}.zip"
    url = f"{updates.RELEASES}/download/{tag}/{name}"
    asset = dict(name=name, browser_download_url=url, state="uploaded")
    data = dict(
        tag_name=tag, draft=False, prerelease=False, assets=[asset], body="unused"
    )
    assert updates.release_info("0.9.9", data, target) == dict(
        current="0.9.9", latest="0.10.0", download=url
    )
    for version in ("0.10.0", "1.0.0"):
        assert updates.release_info(version, data, target)["download"] is None
    page = f"{updates.RELEASES}/tag/{tag}"
    assert updates.release_info("0.9.9", data, None)["download"] == page
    asset["browser_download_url"] = "https://example.org/unsafe"
    assert updates.release_info("0.9.9", data, target)["download"] == page
    data["assets"] = []
    assert updates.release_info("0.9.9", data, target)["download"] == page
    for change in (
        dict(draft=True),
        dict(prerelease=True),
        dict(tag_name="v1.0.0-rc1"),
        dict(tag_name="../other"),
    ):
        with pytest.raises(ValueError):
            updates.release_info("0.9.9", {**data, **change}, target)


def test_check_updates_on_demand_only(tmp_path, monkeypatch):
    calls = []

    async def get(self, url, **kwargs):
        calls.append(url)
        assert url == updates.LATEST and set(kwargs) == {"headers"}
        if len(calls) == 1:
            raise httpx.ReadTimeout("offline")
        return httpx.Response(
            200,
            request=httpx.Request("GET", url),
            json={"tag_name": "v" + APP_VERSION, "prerelease": False, "draft": False},
        )

    async def exercise():
        app = create_app(Session(Store(tmp_path / "api.db")))
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://localhost"
        ) as client:
            path = "/api/updates"
            assert (await client.request("GET", "/api/menu")).is_success
            assert (
                await client.post(
                    path, json={}, headers={"origin": "https://example.org"}
                )
            ).status_code == 403
            assert not calls
            assert (await client.post(path, json={})).status_code == 503
            replies = await asyncio.gather(
                client.post(path, json={}), client.post(path, json={})
            )
            assert all(
                r.json() == dict(current=APP_VERSION, latest=APP_VERSION, download=None)
                for r in replies
            )
            assert len(calls) == 2

    monkeypatch.setattr(httpx.AsyncClient, "get", get)
    asyncio.run(exercise())


def test_latest_save_list_is_fresh_even_on_equal_timestamps(tmp_path, monkeypatch):
    db = Store(tmp_path / "a.db")
    session = Session(db)
    games = [
        Game(dict(small=100, stack=20000, bots=["normal"] * count, interval=20), 7)
        for count in (7, 1, 5)
    ]

    async def exercise():
        async with AsyncClient(
            transport=ASGITransport(app=create_app(session)),
            base_url="http://127.0.0.1",
        ) as client:
            assert (await client.get("/api/saves")).json() == []
            saved = []
            with monkeypatch.context() as patch:
                patch.setattr("backend.poker.storage.saves.time.time", lambda: 42)
                for game in games:
                    saved.append(db.save(game, False))
            rows = (await client.get("/api/saves")).json()
            assert rows == (await client.get("/api/menu")).json()["saves"]
            assert [v["id"] for v in rows] == saved[::-1]
            assert all(
                set(v)
                == {"id", "stamp", "title", "summary", "custom", "revision", "rank"}
                and v["rank"] is None
                for v in rows
            )
            assert all(v["title"] == v["summary"] and not v["custom"] for v in rows)
            assert len(db.load(rows[0]["id"])[0].seats) == 6
            foreign = await client.get(
                "/api/saves", headers={"origin": "https://example.org"}
            )
            assert foreign.status_code == 403

    asyncio.run(exercise())


def test_invalid_payload_and_stale_save(tmp_path):
    db = Store(tmp_path / "a.db")
    session = Session(db)
    settings = dict(small=100, stack=20000, bots=["normal"], interval=20)

    async def exercise():
        async with AsyncClient(
            transport=ASGITransport(app=create_app(session)),
            base_url="http://127.0.0.1",
        ) as client:

            async def post(expected=400, **kw):
                result = await client.post("/api/play", json=kw)
                assert result.status_code == expected

            ver = session.version
            await post(op="new", version=ver, settings={**settings, "small": True})
            await post(200, op="new", version=ver, settings=settings)
            await post(op="save", version=None)
            await post(op="load", version=session.version, id=[])
            state = session.state()
            session.report()
            await post(op="save", version=state["version"])
            assert not db.saves()
            await post(200, op="save", version=session.version)
            assert len(db.saves()) == 1
            foreign = await client.get(
                "/api/menu", headers={"origin": "https://example.org"}
            )
            assert foreign.status_code == 403
            await post(200, op="menu", version=session.version)
            assert (
                session.instance == state["instance"]
                and session.revision > state["revision"]
            )

    asyncio.run(exercise())


@pytest.mark.parametrize("kind", ["blocking", "ignore_cancel", "cancelled"])
def test_late_decision_never_committed_or_saved(tmp_path, kind):
    store = Store(tmp_path / "test.db")
    key = store.set_profile("demo", "https://example.org", "demo", "")

    async def run():
        async def decide(*args):
            if kind == "blocking":
                time.sleep(0.055)
            elif kind == "ignore_cancel":
                try:
                    await asyncio.sleep(10)
                except asyncio.CancelledError:
                    await asyncio.sleep(0.005)
            else:
                raise asyncio.CancelledError
            return ("call", 0)

        s = Session(store, decide, timeout=0.025, delay=lambda: 0)
        g = Game(dict(small=100, stack=20000, bots=["ai:" + key] * 5, interval=20), 51)
        s.game = g
        i = g.actor
        task = asyncio.create_task(s.bot())
        saved = await asyncio.wait_for(s.save(s.version), 1)
        await task
        await asyncio.sleep(0.02)
        assert len(g.events) == 3 and g.seats[i].action == "Fold"
        assert g.snapshot() == store.load(saved)[0].snapshot()

    asyncio.run(run())


def test_wrong_turn_cannot_skip_elimination(tmp_path):
    s = Session(Store(tmp_path / "test.db"))
    for seed in range(20):
        g = Game(dict(small=100, stack=1000, bots=["normal"] * 3, interval=20), seed)
        while not g.done:
            g.act("allin" if g.actor in (0, 1) else "fold")
        if g.seats[0].rank:
            break
    assert g.seats[0].rank and len(g.alive()) > 1
    s.game = g
    with pytest.raises(ValueError):
        s.command(dict(op="next", version=s.version))
    s.command(dict(op="watch", version=s.version))
    with pytest.raises(ValueError):
        s.command(dict(op="watch", version=s.version))
