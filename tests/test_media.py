"""Public-information invariants, split-pot equity and preference persistence."""

import asyncio
import json
import wave
from copy import deepcopy
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from backend.poker.agents.equity import revealed_equity
from backend.poker.api import create_app
from backend.poker.engine import Game
from backend.poker.engine.public import table_view
from backend.poker.session import Session
from backend.poker.session.events import settlement
from backend.poker.storage import Store


def test_effects_survive_server_restart_and_are_broadcast(tmp_path):
    async def run():
        db = Store(tmp_path / "av.db")
        s = Session(db)
        async with AsyncClient(
            transport=ASGITransport(app=create_app(s)), base_url="http://localhost"
        ) as client:
            defaults = (await client.get("/api/menu")).json()["effects"]
            assert (
                defaults["speed"] == 1
                and defaults["ink"] == "classic"
                and defaults["decor"]
            )
            values = {
                **defaults,
                "speed": 1.5,
                "ink": "four",
                "shake": False,
                "crt": True,
                "muted": True,
                "ui": 9,
            }
            with s.subscribe() as q:
                q.get_nowait()
                result = await client.post("/api/effects", json=values)
                assert result.status_code == 200 and result.json() == values
                frame = q.get_nowait()
                assert frame == dict(
                    effects=values, instance=s.instance, effects_revision=1
                )
                patched = (
                    await client.post("/api/effects?snapshot=true", json={"music": 23})
                ).json()
                values["music"] = 23
                assert (
                    patched
                    == q.get_nowait()
                    == dict(effects=values, instance=s.instance, effects_revision=2)
                )
                # Idempotent patches do not change the game revision or re-publish a stale cue.
                await client.post("/api/effects", json={"music": 23})
                assert q.empty() and s.revision == 0
            assert s.speed == 1.5
            for bad in [
                {"speed": 0.2},
                {"speed": True},
                {"decor": 0},
                {"music": 101},
                {"gain": 10},
                {"master": -1},
            ]:
                assert (
                    await client.post("/api/effects", json={**values, **bad})
                ).status_code == 400
        other = Session(Store(tmp_path / "av.db"))
        async with AsyncClient(
            transport=ASGITransport(app=create_app(other)), base_url="http://localhost"
        ) as client:
            assert (await client.get("/api/menu")).json()["effects"] == values
            assert other.speed == 1.5

    asyncio.run(run())


def test_public_equity_no_muck_or_future():
    g = Game(dict(stack=500, small=100, interval=1, bots=["easy"] * 3), 52)
    g.act("fold")
    folded = g.events[-1][1]
    g.act("allin")
    assert not g.done
    with pytest.raises(ValueError):
        revealed_equity(table_view(g))
    while not g.done:
        g.act("call")
    a = table_view(g, 1)
    b = deepcopy(a)
    b["seats"][folded]["hole"] = ["Ac", "Jd"]
    b["seats"][1]["style"] = "nit"
    b.update(deck=["Ah"], future=["2s", "6s"], winner=2)
    assert not revealed_equity(a)["exact"]
    assert revealed_equity(a) == revealed_equity(b)
    assert sum(revealed_equity(a)["shares"].values()) == pytest.approx(1)
    c = table_view(g, 2)
    assert revealed_equity(c)["exact"] and not revealed_equity(a)["main"]
    river = revealed_equity(table_view(g, 3))["shares"]
    for i, s in enumerate(g.seats):
        assert abs(s.won - river.get(str(i), 0) * sum(p["amount"] for p in g.pots)) < 1


def test_main_split_and_side_equity():
    # Three players. Short stack ties main with seat 1, seat 1 also wins side.
    view = dict(
        board=["Ks", "Qh", "Jd", "Tc", "3d"],
        seats=[
            dict(playing=True, folded=False, paid=p, hole=h)
            for p, h in [(100, ["Ac", "4d"]), (300, ["As", "2c"]), (300, ["Kh", "Kc"])]
        ],
    )
    result = revealed_equity(view)
    assert result["shares"] == pytest.approx({"0": 150 / 700, "1": 550 / 700, "2": 0})
    assert result["exact"]


def test_royal_precedence_and_duel_only_after_elimination():
    g = Game(dict(stack=400, small=100, interval=1, bots=["normal"] * 2), 13)
    g.seats[0].hole = ["As", "Ks"]
    g.seats[1].hole = ["Kd", "Kh"]
    g.seats[2].hole = ["Tc", "9c"]
    g.seats[1].folded = True
    g.seats[0].won = 800
    g.seats[0].label = "同花顺"
    g.board = ["Qs", "Js", "Ts", "5d", "3s"]
    g.done = g.show = True
    g.pots = [dict(amount=800, winners=[0])]
    awards = settlement(g)
    assert "duel" not in [a["kind"] for a in awards]
    assert (
        next(a for a in awards if a["kind"] == "award")["awards"][0]["label"]
        == "皇家同花顺"
    )
    assert set(table_view(g)["best"]["0"]) == set(["As", "Ks", "Qs", "Js", "Ts"])
    g.seats[2].rank = 3
    assert [a["kind"] for a in settlement(g)][-2:] == ["out", "duel"]
    g.seats[2].hole = []
    assert "duel" not in [a["kind"] for a in settlement(g)]
    hu = Game(dict(stack=200, small=100, interval=0, bots=["normal"]), 1)
    hu.act("allin")
    assert "duel" not in [a["kind"] for a in settlement(hu)]


def test_packaged_audio_and_loop_lengths():
    root = Path(__file__).parents[1] / "frontend/public/audio"
    for name, bpm, bars in [("neon", 90, 16), ("velvet", 84, 24), ("podium", 100, 12)]:
        with wave.open(str(root / (name + ".wav")), "rb") as audio:
            assert audio.getnchannels() == 2 and audio.getsampwidth() == 2
            assert audio.getnframes() / audio.getframerate() == pytest.approx(
                240 * bars / bpm, abs=0.001
            )
    with wave.open(str(root / "foley.wav"), "rb") as audio:
        clips = json.loads((root / "clips.json").read_text())
        assert len(clips) == 9
        for start, duration in clips.values():
            assert (
                start >= 0
                and 0 < duration
                and start + duration
                <= audio.getnframes() / audio.getframerate() + 0.001
            )
