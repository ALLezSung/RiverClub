import asyncio
import time

import pytest
from httpx import ASGITransport, AsyncClient

from backend.poker.api import create_app
from backend.poker.engine import Game
from backend.poker.session import Session
from backend.poker.storage import Store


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
