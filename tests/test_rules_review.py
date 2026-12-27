import json
from random import Random

import pytest

from backend.poker.engine import Game, InvalidAction
from backend.poker.storage import Store


def table(n=4, stack=20000, seed=0):
    return Game(
        dict(small=100, stack=stack, bots=["normal"] * (n - 1), interval=20), seed
    )


def opening():
    g = table(6)
    while g.street == 0:
        g.act("check" if g.legal()["check"] else "call")
    s = g.seats[g.actor]
    g.seats[g.dealer].chips += s.chips - 50
    s.chips = 50
    return g


def test_short_opening_counts_but_cannot_be_sent_as_regular_raise():
    g = opening()
    before = g.snapshot()
    assert g.legal()["minimum"] is None
    with pytest.raises(InvalidAction):
        g.act("raise", 50)
    assert before == g.snapshot()
    g.act("allin")
    assert g.nbet == 1 and g.legal()["minimum"] == 250
    for total in (250, 450, 650, 850):
        g.act("raise", total)
    assert g.nbet == 5 and not g.legal()["allin"] and g.legal()["minimum"] is None


def test_same_hand_equal_stacks_share_place_and_pay_once():
    g = table(stack=200)
    while not g.done:
        g.act("call")
    assert [s.rank for s in g.seats] == [2, 2, 2, 0]
    state = g.snapshot()
    with pytest.raises(ValueError):
        g.finish()
    view = g.view()
    view["pots"][0]["winners"].clear()
    view["events"][0].clear()
    view["seats"][0]["hole"].clear()
    assert state == g.snapshot() == Game.restore(state).snapshot()
    state["pots"][0]["winners"] = [0]
    with pytest.raises(ValueError):
        Game.restore(state)


@pytest.mark.parametrize(
    "field", ["actor", "inc", "nbet", "top", "street", "events", "mode", "extra"]
)
def test_replay_rejects_inconsistent_state(field):
    g = table()
    state = g.snapshot()
    if field == "events":
        state["events"][0][0] = False
    elif field == "mode":
        state["seats"][1]["mode"] = "hard"
    elif field == "extra":
        state["act"] = None
    elif field == "actor":
        state["actor"] = (g.actor + 1) % len(g.seats)
    else:
        state[field] += 1
    with pytest.raises(ValueError):
        Game.restore(state)
    assert Game.restore(g.snapshot()).snapshot() == g.snapshot()


def test_migrate_legacy_opening_only_when_version_matches(tmp_path):
    db = Store(tmp_path / "old.db")
    g = opening()
    g.act("allin")
    ident = db.save(g, False)
    old = g.snapshot()
    old["nbet"] = 0

    def write(version):
        with db.db() as con:
            con.execute(
                "update saves set state=? where id=?",
                (json.dumps(dict(version=version, game=old, spectate=False)), ident),
            )

    write(2)
    with pytest.raises(ValueError):
        db.load(ident)
    write(1)
    assert db.load(ident)[0].snapshot() == g.snapshot()


def test_random_save_boundaries():
    for seed in range(24):
        rng = Random(seed)
        g = table(2 + seed % 7, rng.randint(200, 2500), seed)
        for _ in range(60):
            assert Game.restore(g.snapshot()).snapshot() == g.snapshot()
            if g.done:
                if len(g.alive()) == 1:
                    break
                g.start()
                continue
            legal = g.legal()
            choices = ["call", "fold"] if legal["call"] else ["check"]
            if legal["allin"]:
                choices.append("allin")
            if legal["minimum"]:
                choices.append("raise")
            g.act(rng.choice(choices), legal["minimum"] or 0)
