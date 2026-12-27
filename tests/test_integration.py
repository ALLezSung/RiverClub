import asyncio
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

from backend.poker.agents.model import STYLE_PROMPTS, request
from backend.poker.engine import Game
from backend.poker.session import Session
from backend.poker.storage import Store


def test_compatible_http():
    received = []

    class Reply(BaseHTTPRequestHandler):
        def do_POST(self):
            received.append(
                (
                    self.path,
                    json.loads(self.rfile.read(int(self.headers["Content-Length"]))),
                )
            )
            self.send_response(200)
            self.end_headers()
            self.wfile.write(
                json.dumps(
                    {"choices": [{"message": {"content": '{"action":"call"}'}}]}
                ).encode()
            )

    with ThreadingHTTPServer(("127.0.0.1", 0), Reply) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            g = Game(dict(small=100, stack=20000, bots=["normal"] * 5, interval=20), 13)
            view = {**g.view(g.actor), "style": "tag"}
            config = dict(
                url=f"http://127.0.0.1:{server.server_port}/v1",
                key="mock",
                model="test",
            )
            assert asyncio.run(request(config, view)) == ("call", 0)
            [(path, body)] = received
            assert path == "/v1/chat/completions"
            payload = json.loads(body["messages"][1]["content"])
            assert [s["hole"] for s in payload["seats"] if s["hole"]] == [
                g.seats[g.actor].hole
            ]
            assert "deck" not in payload
            assert STYLE_PROMPTS["tag"] in body["messages"][0]["content"]
            assert body["model"] == "test"
            assert not any(
                {"mode", "style", "model"} & s.keys() for s in payload["seats"]
            )
        finally:
            server.shutdown()


def test_elimination_and_fast(tmp_path):
    async def run():
        called = []

        async def forbidden(*args):
            called.append(1)
            return "check", 0

        db = Store(tmp_path / "t.db")
        profile = db.set_profile("A", "https://example.com/v1", "custom", "")
        s = Session(db, forbidden, delay=lambda: 0)
        g = Game(
            dict(stack=1000, small=100, interval=1, bots=["ai:" + profile] * 3), 26
        )
        # Tournament fixture immediately after the human busts.
        g.seats[0].rank = 4
        g.seats[1].chips += g.seats[0].chips + g.seats[0].paid
        g.seats[0].chips = g.seats[0].paid = g.seats[0].bet = 0
        g.done = True
        for seat in g.seats[1:]:
            seat.chips += seat.paid
            seat.bet = seat.paid = 0
        g.actor = None
        g.validate()
        s.clients.add(asyncio.Queue(maxsize=4))
        s.replace(g)
        s.command({"op": "fast", "version": s.version})
        await asyncio.wait_for(s.task, 5)
        assert not called
        assert len(g.alive()) == 1 and sum(s.chips for s in g.seats) == 4000

    asyncio.run(run())
