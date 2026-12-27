import asyncio

import pytest

from backend.poker.engine import Game
from backend.poker.session import Session
from backend.poker.storage import Store


@pytest.mark.parametrize("kind", ["legal", "late", "bad", "network", "check"])
def test_save_during_model(tmp_path, kind):
    store = Store(tmp_path / "test.db")
    key = store.set_profile("A", "https://example.com/v1", "custom", "")

    async def run():
        calls = []

        async def decide(profile, v):
            calls.append(1)
            await asyncio.sleep(0.05 if kind == "late" else 0.005)
            if kind == "network":
                raise OSError()
            return ("raise", 5) if kind in ("bad", "check") else ("call", 0)

        session = Session(store, decide, 0.022 if kind == "late" else 1, lambda: 0)
        g = Game(dict(stack=20000, small=100, interval=20, bots=["normal"] * 5), 51)
        if kind == "check":
            while g.street == 0:
                g.act("check" if g.legal()["check"] else "call")
        i = g.actor
        assert i != 0
        g.settings["bots"][i - 1] = g.seats[i].mode = "ai:" + key
        session.game = g
        bot = asyncio.create_task(session.bot())
        await asyncio.sleep(0)
        assert not store.saves()
        result = await session.save(session.version)
        await bot
        saved, _ = store.load(result)
        assert len(calls) == 1 and saved.snapshot() == g.snapshot()
        assert saved.seats[i].action == (
            "Call" if kind == "legal" else "Check" if kind == "check" else "Fold"
        )
        assert saved.actor != i

    asyncio.run(run())


def test_stale(tmp_path):
    s = Session(Store(tmp_path / "test.db"))
    with pytest.raises(ValueError):
        s.command({"op": "new", "version": "old", "settings": {}})
    assert s.store.settings() is None


def test_windows_profile(tmp_path):
    db = Store(tmp_path / "test.db")
    id = db.set_profile("demo", "https://example.com/v1", "mock", "test-only-key")
    assert db.profile(id)["key"] == "test-only-key"
    assert "key" not in db.profiles()[0]
    assert b"test-only-key" not in db.path.read_bytes()
