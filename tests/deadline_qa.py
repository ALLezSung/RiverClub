"""Real 12-second clock and loopback HTTP, separate from the quick regression suite."""

import asyncio
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Event, Thread
from time import perf_counter

from httpx import ASGITransport, AsyncClient

from backend.poker.agents.model import STYLE_PROMPTS
from backend.poker.api import create_app
from backend.poker.engine import Game
from backend.poker.session import Session
from backend.poker.storage import Store
from backend.poker.tournament import Progress

from .workspace import temporary_directory


async def exercise(path, host, entered, release, records):
    session = Session(Store(path))
    assert session.timeout == 12
    async with AsyncClient(
        transport=ASGITransport(app=create_app(session)), base_url="http://localhost"
    ) as client:
        ids = []
        for label in ("waiting", "ready"):
            profile = dict(
                url=host + "/v1", model=label, name=label, key="local-mock-" + label
            )
            saved = await client.post("/api/profiles", json=profile)
            assert saved.status_code == 200
            ids.append("ai:" + saved.json()["id"])
        assert "local-mock" not in (await client.get("/api/menu")).text

        async def save():
            return await client.post(
                "/api/play", json={"op": "save", "version": session.version}
            )

        game = Game(
            dict(
                small=100, stack=20000, interval=20, bots=ids, styles=["tag", "station"]
            ),
            0,
        )
        assert game.actor == 1
        session.game = game
        session.progress = Progress.begin(game)
        t0 = perf_counter()
        task = asyncio.create_task(session.bot())
        async with asyncio.timeout(5):
            while not entered.is_set():
                await asyncio.sleep(0.05)
        await asyncio.sleep(3)
        pending = asyncio.create_task(save())
        await asyncio.sleep(0.08)
        assert session.state()["saving"] and not session.store.saves()
        copy = asyncio.create_task(save())
        async with asyncio.timeout(12):
            first, second, _ = await asyncio.gather(pending, copy, task)
        total = perf_counter() - t0
        assert first.status_code == second.status_code == 200
        assert 11.9 <= total < 13.6, total
        assert game.seats[1].action == "Fold" and not session.state()["saving"]
        saved = session.store.saves()
        assert (
            len(saved) == 1
            and session.store.load(saved[0]["id"])[0].snapshot() == game.snapshot()
        )
        release.set()
        assert game.actor == 2
        go = perf_counter()
        await session.bot()
        ordinary = perf_counter() - go
        assert 0.98 <= ordinary <= 3.4, ordinary
        assert game.seats[2].action == "Call"
        assert len(game.events) == 4 and len(records) == 2
        for i, ((route, auth, body), label, style) in enumerate(
            zip(records, ("waiting", "ready"), ("tag", "station"), strict=True), 1
        ):
            assert route == "/v1/chat/completions" and body["model"] == label
            assert auth == "Bearer local-mock-" + label
            assert STYLE_PROMPTS[style] in body["messages"][0]["content"]
            v = json.loads(body["messages"][1]["content"])
            assert v["actor"] == i and v["seats"][i]["hole"] == game.seats[i].hole
            assert all(not s["hole"] for k, s in enumerate(v["seats"]) if k != i)
            assert not ({"deck", "burn", "seed", "profiles", "settings"} & v.keys())
        assert len(session.store.saves()) == 1
        print(
            "Two simulated seat profiles, one timeout, two concurrent save requests, one save. Elapsed:",
            round(total, 3),
            "s. Normal pause:",
            round(ordinary, 3),
            "s.",
        )


def run():
    entered, release = Event(), Event()
    records = []

    class Mock(BaseHTTPRequestHandler):
        def log_message(self, *args):
            return

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            records.append((self.path, self.headers.get("Authorization"), body))
            if body["model"] == "waiting":
                entered.set()
                release.wait(18)
            try:
                self.send_response(200)
                self.end_headers()
                self.wfile.write(
                    json.dumps(
                        dict(choices=[dict(message=dict(content='{"action":"call"}'))])
                    ).encode()
                )
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass  # cancellation closes the first request

    with (
        ThreadingHTTPServer(("127.0.0.1", 0), Mock) as server,
        temporary_directory() as folder,
    ):
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            asyncio.run(
                exercise(
                    Path(folder) / "local.db",
                    f"http://127.0.0.1:{server.server_port}",
                    entered,
                    release,
                    records,
                )
            )
        finally:
            release.set()
            server.shutdown()
            thread.join(3)


if __name__ == "__main__":
    run()
