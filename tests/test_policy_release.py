"""Exercise the same policy selection and deterministic decisions as on the table."""

import asyncio
from collections import Counter

import pytest

from backend.poker.agents import local, reference, registry
from backend.poker.agents.price import forecast
from backend.poker.agents.randomness import decision_seed
from backend.poker.agents.v2 import bundle
from backend.poker.agents.v2.policy import distribution
from backend.poker.agents.v2.spot import Spot
from backend.poker.engine import Game
from backend.poker.session import Session
from backend.poker.storage import Store
from training.arena import cases, tournament
from training.fixtures import examples


def test_policy_fallback_and_opt_out(monkeypatch):
    def malformed():
        raise ValueError("corrupt")

    assert registry.resolve("v2").distribution is distribution
    assert registry.resolve("v1").choose is local.choose
    monkeypatch.setattr(bundle, "load", malformed)
    assert registry.resolve("v2").choose is local.choose
    with pytest.raises(ValueError):
        registry.resolve("v3")


def test_live_policy_matches_review_without_remote_calls(monkeypatch):
    g = Game(dict(small=100, stack=20000, bots=["normal"] * 5, interval=20), 93)
    monkeypatch.setattr(reference, "current", lambda: registry.resolve("v2"))
    seen = []
    while not g.done:
        if g.actor == 0:
            v = g.view()
            options, estimate = distribution(v, "hard", 2702, review=True)
            best = max(options, key=options.get)
            assert options == distribution(v, "hard", 2702)[0]
            assert reference.reference(v) == dict(
                equity=estimate.share, option=dict(move=best[0], target=best[1])
            )
            seen.append(g.street)
        g.act("check" if g.legal()["check"] else "call")
    assert seen == [0, 1, 2, 3]


def test_model_sees_only_its_own_style_and_cards(tmp_path):
    seen = []

    async def record(profile, view):
        seen.append(view)
        return "call", 0

    async def play():
        db = Store(tmp_path / "mock.db")
        model = db.set_profile("Test", "https://example.com/v1", "example", "private")
        cfg = dict(
            small=100,
            stack=20000,
            bots=["ai:" + model] * 5,
            styles=["lag", "tag", "maniac", "nit", "station"],
            interval=20,
        )
        g = next(game for seed in range(20) if (game := Game(cfg, seed)).actor != 0)
        s = Session(db, record, delay=lambda: 0)
        s.replace(g)
        i = g.actor
        expected = g.view(i)
        await s.bot()
        assert seen == [{**expected, "style": cfg["styles"][i - 1]}]
        assert [p["hole"] for p in seen[0]["seats"] if p["hole"]] == [g.seats[i].hole]
        assert "private" not in str(seen)
        s.replace()

    asyncio.run(play())


@pytest.mark.parametrize("n", [2, 6, 8])
def test_tournament_independent_of_worker_timing(n):
    job = next(j for j in cases("C", 1, 82001) if len(j[1]) == n)
    result = tournament(job)[2]
    other = tournament(job)[2]
    assert {k: r.values for k, r in result.items()} == {
        k: r.values for k, r in other.items()
    }
    total = sum((r.values for r in result.values()), Counter())
    assert total["rank"] == n * (n + 1) / 2
    assert total["entrants"] == n and total["wins"] == 1
    assert not total["illegal"] and not total["safety_fallback"]
    assert all(x.values["actions"] == len(x.times) for x in result.values())


def test_separate_deal_and_decision_streams():
    token = decision_seed(1234567890, 15, 7)
    assert type(token) is bytes and len(token) == 16
    assert token == decision_seed(1234567890, 15, 7)
    assert (
        len(
            {
                token,
                decision_seed(1234567890, 15, 8),
                decision_seed(1234567890, 16, 7),
                decision_seed(1234567891, 15, 7),
            }
        )
        == 4
    )


def test_covered_price_when_blinds_cannot_cover_a_nominal_call():
    view = dict(examples())["short_blinds"]
    spot = Spot.parse(view)
    assert view["legal"]["call"] == 200
    assert spot.price == pytest.approx(101 / 302)
    risk, layers = forecast(view, 0, [0, 1, 2])
    assert risk == 101 and layers == [(303, [0, 1, 2])]
    risk, layers = forecast(view, 0, [0, 2])
    assert risk == 101 and layers == [(302, [0, 2])]
    _, estimate = distribution(view, "hard", 91, review=True)
    assert 101 / 303 <= estimate.price <= 101 / 302
    options, _ = distribution(view, "hard", 91)
    assert set(m[0] for m in options) <= {"fold", "call"}


def test_last_river_action_outright_nuts_always_value_bets():
    v = dict(examples())["river_nuts"]
    options, _ = distribution(v, "hard", 317)
    assert all(m[0] in ("raise", "allin") for m in options)


def test_one_blind_and_pending_callers():
    fixtures = dict(examples())
    options, estimate = distribution(fixtures["forced_hu"], "hard", 10)
    assert options == {("allin", 0): 1.0}
    assert estimate.trials == 0 and estimate.share > estimate.price == 0.25
    for seed in range(16):
        v = fixtures["behind_QQ"]
        options, estimate = distribution(v, "hard", seed)
        assert 1 / 8 < estimate.price < 2000 / 4300
        assert ("allin", 0) in options and options[("allin", 0)] > 0.95
