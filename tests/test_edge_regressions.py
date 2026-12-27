"""Tricky end-of-street cases shared by settlement, public cues, and archives."""

from collections import Counter

from backend.poker.analysis.archive import capture
from backend.poker.analysis.career import Result, accumulate, blank
from backend.poker.analysis.review import review
from backend.poker.engine import Game
from backend.poker.session.events import Before, action_cues
from backend.poker.session.feed import HandFeed
from backend.poker.tournament import Progress


def table(n, seed, stack=20000, interval=0):
    return Game(
        {
            "small": 100,
            "stack": stack,
            "interval": interval,
            "bots": ["normal"] * (n - 1),
        },
        seed,
    )


def collect(cues):
    (cue,) = (c for c in cues if c["kind"] == "collect")
    return cue


def test_short_allin_after_called_three_bet_is_not_a_second_three_bet():
    g = table(4, 3)
    assert g.actor == 0
    g.seats[1].chips = 1600
    g.seats[3].chips += 18400
    g.act("raise", 500)
    g.act("call")
    g.act("raise", 1500)
    g.act("fold")
    g.act("call")
    g.act("allin")
    g.act("call")
    assert g.actor == 0 and g.nbet == 3 and not g.legal()["allin"]
    g.act("fold")
    assert Game.restore(g.snapshot()).snapshot() == g.snapshot()
    book = blank()
    accumulate(book, Result.from_game(g), True)
    assert book["metrics"]["Fold to 3-Bet"] == [0, 1]
    assert book["metrics"]["4-Bet"] == [0, 1]
    assert book["metrics"]["面对全下跟注"] == [0, 1]


def test_heads_up_fold_returns_unmatched_shove_without_collecting_it():
    g = table(2, 1)
    g.act("allin")
    before = Before.capture(g)
    g.act("fold")
    assert not g.show and g.pots == [{"amount": 400, "winners": [0]}]
    cue = collect(action_cues(g, before))
    assert cue["bets"] == [200, 200]
    assert cue["refunds"] == [19800, 0]
    assert sum(t["amount"] for t in cue["transfers"]) == 400


def test_flop_four_pots_move_each_new_chip_once_without_preflop_money():
    g = table(5, 4, 1000)
    for seat, start in zip(g.seats, [300, 600, 900, 1200, 2000], strict=True):
        seat.chips = start - seat.paid
    while g.street == 0:
        g.act("check" if g.legal()["check"] else "call")
    assert g.actor == 4 and all(s.paid == 200 for s in g.seats)
    while not g.done:
        before = Before.capture(g)
        g.act("allin")
    assert [p["amount"] for p in g.pots] == [1500, 1200, 900, 600]
    assert Game.restore(g.snapshot()).snapshot() == g.snapshot()
    cue = collect(action_cues(g, before))
    assert cue["bets"] == [100, 400, 700, 1000, 1000]
    assert cue["refunds"] == [0, 0, 0, 0, 800]
    moved = Counter()
    for t in cue["transfers"]:
        assert t["amount"] > 0
        moved[t["seat"], t["pool"]] += t["amount"]
    assert moved == {
        (i, p): 100 if p == 0 else 300 for p in range(4) for i in range(p, 5)
    }


def test_short_big_blind_auto_showdown_collects_once_before_runout():
    g = table(2, 1, 200, 1)
    progress = Progress.begin(g)
    g.act("fold")
    progress.finish(g)
    g.start()
    progress.next_hand()
    assert g.done and g.show and g.events == [[0, 1, "SB", 150], [0, 0, "All in", 100]]
    feed = HandFeed()
    cues = feed.commit(g, None, progress.records, False)
    assert [c["kind"] for c in cues] == ["deal", "collect", "open"]
    assert collect(cues)["bets"] == [100, 100]
    assert collect(cues)["refunds"] == [0, 50]
    assert feed.view(g)["pot"] == 200 and feed.reveal == 0
    assert progress.finish(g) and not progress.finish(g)
    assert [r.hands for r in progress.records] == [2, 2]
    record = capture(g)
    for index in range(5):
        assert review(record, index)["game"]["board"] == feed.view(g)["board"]
        if index < 4:
            assert all(c["kind"] != "collect" for c in feed.step(g))


def test_dead_small_blind_walk_has_no_award_or_unearned_profit():
    g = table(4, 0, 200)
    g.act("call")
    g.act("fold")
    g.act("fold")
    assert g.done and g.seats[g.bb].rank == 4
    g.start()
    assert g.sb == -1 and g.bb == 3
    while not g.done:
        before = Before.capture(g)
        g.act("fold")
    cue = collect(action_cues(g, before))
    assert not g.pots and not cue["transfers"]
    assert cue["refunds"] == [0, 0, 0, 200]
    assert not any(s.won or s.paid for s in g.seats)
    assert Game.restore(g.snapshot()).snapshot() == g.snapshot()
    hand = capture(g)
    assert review(hand, 2)["net"] == 0


def test_alternate_river_changes_winner_but_not_prior_cues_or_equity():
    a = table(4, 0)
    a.act("fold")
    a.act("allin")
    a.act("fold")
    b = Game.restore(a.snapshot())
    # The first eight draws include three burns. Only the river differs.
    b.deck[-8], b.deck[10] = b.deck[10], b.deck[-8]
    b.seats[1].hole[0], b.deck[1] = b.deck[1], b.seats[1].hole[0]
    b.settings["styles"][0] = "maniac"
    b.settings["bots"][0] = b.seats[1].mode = "hard"
    feeds = []
    for g in (a, b):
        feed = HandFeed()
        progress = Progress.begin(g)
        before = Before.capture(g)
        g.act("call")
        cues = feed.commit(g, before, progress.records, False)
        frames = [(cues, feed.view(g))]
        for _ in range(2):
            frames.append((feed.step(g), feed.view(g)))
        feeds.append(frames)
    assert a.board[:4] == b.board[:4] and a.board[-1] != b.board[-1]
    assert a.pots[0]["winners"] == [2] and b.pots[0]["winners"] == [0]
    assert feeds[0] == feeds[1]
