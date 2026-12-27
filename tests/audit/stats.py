"""Independent checks against actions observed live, using only synthetic data."""

import json
from fractions import Fraction
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from backend.poker.analysis.archive import capture
from backend.poker.analysis.career import Result, accumulate, blank
from backend.poker.analysis.export import export_csv
from backend.poker.analysis.review import review
from backend.poker.engine import Game
from backend.poker.storage import Store
from backend.poker.tournament import Progress

SEED = 924177
MATCHES = 1050
STORED_HANDS = 2000


def check_one(g, rng, seen):
    metrics = {k: [0, 0] for k in blank()["metrics"]}

    def count(k, hit):
        metrics[k][1] += 1
        metrics[k][0] += hit

    def history(phase):
        return [e for e in log if e.st == phase]

    def attacks(phase):
        return [e for e in history(phase) if e.aggressive]

    def unopened():
        return not any(a.invested for a in log)

    def steal_position():
        players = [
            i for i in g.order(g.bb) if g.seats[i].hole and i not in (g.sb, g.bb)
        ]
        return g.sb == 0 or 0 in players[-2:]

    log = []

    sizes = [[0] * 4 for _ in range(4)]
    while not g.done:
        legal = g.legal()
        options = ["check" if legal["check"] else "call"] * 6
        if legal["fold"]:
            options += ["fold"] * 3
        if legal["minimum"]:
            options += ["raise"] * 3
        if legal["allin"]:
            options += ["allin"]
        move = rng.choice(options)
        target = 0
        if move == "raise":
            low = legal["minimum"]
            target = rng.choice(
                [
                    low,
                    rng.randint(low, min(legal["maximum"], low + g.big * 3)),
                    rng.randint(low, legal["maximum"]),
                ]
            )
        a = SimpleNamespace()
        a.actor, a.st, a.level = g.actor, g.street, g.nbet
        s = g.seats[a.actor]
        pot = sum(ss.paid for ss in g.seats)
        prev, top = s.bet, g.top
        active = g.active()
        can_raise = (
            legal["allin"] and legal["maximum"] > top or legal["minimum"] is not None
        )
        g.act(move, target)
        _, _, name, final = g.events[-1]
        a.aggressive = final > top
        a.full = legal["minimum"] is not None and final >= legal["minimum"]
        a.invested = final > prev
        a.flat = a.invested and not a.aggressive
        a.shove = name == "All in"
        a.checked = name == "Check"
        a.folded = name == "Fold"
        a.cbet = False
        earlier = history(a.st)
        raises = attacks(a.st)
        prior = attacks(a.st - 1)
        last = prior[-1].actor if prior else None
        if a.st == 1 and not raises and last == a.actor and a.aggressive:
            a.cbet = True
        if a.actor == 0:
            if legal["allin"]:
                count("All-in", a.shove)
            if raises and raises[-1].shove and legal["call"]:
                count("面对全下跟注", a.flat)
            if a.aggressive:
                pct = Fraction(final - top, pot + legal["call"])
                ix = (pct >= Fraction(2, 5)) + (pct >= Fraction(3, 4)) + (pct > 1)
                sizes[a.st][ix] += 1
            if a.st == 0:
                if not raises and legal["call"]:
                    count("Limp", a.flat)
                if unopened() and can_raise:
                    count("RFI", a.aggressive)
                    if steal_position():
                        count("ATS", a.aggressive)
                if g.bb == 0 and not any(e.actor == 0 for e in log) and legal["call"]:
                    count("大盲防守", not a.folded)
                if a.level in (2, 3) and legal["minimum"] is not None:
                    count(f"{a.level + 1}-Bet", a.full)
                if a.level in (1, 2) and a.full:
                    count("开池尺度" if a.level == 1 else "3-Bet 尺度", final / g.big)
                if (
                    any(h.actor == 0 and h.full and h.level == 1 for h in raises)
                    and raises[-1].full
                    and raises[-1].level == 2
                ):
                    i = log.index(raises[-1])
                    if not any(e.actor == 0 for e in log[i + 1 :]) and legal["call"]:
                        count("Fold to 3-Bet", a.folded)
            else:
                metrics["AF"][0] += a.aggressive
                metrics["AF"][1] += a.flat
                if not a.checked:
                    count("Agg%", a.aggressive)
                if not raises and can_raise and not any(h.actor == 0 for h in earlier):
                    if a.st == 1 and last == 0:
                        count("C-Bet", a.aggressive)
                    if (
                        last is not None
                        and last != 0
                        and last in active
                        and not any(h.actor == last for h in earlier)
                    ):
                        count("Donk Bet", a.aggressive)
                if raises and raises[-1].cbet and legal["call"]:
                    count("Fold to C-Bet", a.folded)
                me = [h for h in earlier if h.actor == 0]
                if me and me[-1].checked and can_raise and legal["call"]:
                    count("Check-Raise", a.aggressive)
        log.append(a)
    if not g.seats[0].hole:
        assert Result.from_game(g) is None
        return len(log)
    hero = g.seats[0]
    won = hero.won > hero.paid
    flop = bool(g.board) and not any(h.actor == 0 and h.folded for h in history(0))
    show = g.show and not hero.folded
    if flop:
        count("WTSD", show)
        count("WWSF", won)
    if show:
        count("W$SD", won)
    pre = [h for h in history(0) if h.actor == 0]
    count("VPIP", any(h.invested for h in pre))
    count("PFR", any(h.aggressive for h in pre))
    book = blank()
    accumulate(book, Result.from_game(g), True)
    for k, row in metrics.items():
        assert row == book["metrics"][k], (k, row, book["metrics"][k], g.events)
        if k not in seen:
            seen[k] = [0, 0]
        for i, v in enumerate(row):
            seen[k][i] += v
    assert sizes == book["sizes"], (sizes, book["sizes"])
    if pre:
        assert book["choices"]["entries"] == metrics["VPIP"][0]
    return len(log)


def audit(temp):
    rng = Random(SEED)
    seen = {}
    total = played = reviews = actions = 0
    with TemporaryDirectory(dir=temp) as folder:
        store = Store(Path(folder) / "audit.sqlite")
        sample = blank()
        for match in range(MATCHES):
            count = 2 + match % 7
            small = rng.choice([1, 3, 50, 100, 101, 317, 10000, 1000000])
            stack = rng.choice(
                [
                    2 * small,
                    5 * small + 1,
                    17 * small,
                    123 * small,
                    rng.randint(small * 2, 100000000),
                ]
            )
            settings = {
                "small": small,
                "stack": min(stack, 100000000),
                "bots": ["normal"] * (count - 1),
                "interval": rng.choice([1, 2, 7, 20, 0]),
            }
            g = Game(settings, rng.getrandbits(70))
            p = Progress.begin(g)
            for number in range(45):
                actions += check_one(g, rng, seen)
                total += 1
                assert p.finish(g)
                assert not p.finish(g)
                assert Progress.restore(g, p.snapshot()) == p
                h = Result.from_game(g)
                if h:
                    accumulate(sample, h, number == 0)
                    if played < STORED_HANDS:
                        p.generation = store.journal.record(p.hand_key, p.generation, h)
                    played += 1
                if total % 17 == 0:
                    hand = capture(g)
                    f = review(hand, 0, advisor=lambda _: None)
                    end = review(hand, f["steps"] - 1, advisor=lambda _: None)
                    assert end["game"]["pots"] == g.pots
                    assert end["net"] == g.seats[0].won - g.seats[0].paid
                    reviews += 1
                if len(g.alive()) == 1:
                    break
                g.start()
                p.next_hand()
        assert sample["metrics"] == seen
        assert sample["totals"]["hands"] == played

        row = store.journal.stats()
        assert row["totals"]["hands"] == STORED_HANDS
        assert len(row["cards"]) == 169
        with store.db() as con:
            rows = {
                table: con.execute("select count(*) from " + table).fetchone()[0]
                for table in ("career", "favorites", "saves")
            }
        assert rows == dict(career=1, favorites=0, saves=0)
        return dict(
            seed=SEED,
            matches=MATCHES,
            hands=total,
            decisions=actions,
            career=played,
            watching=total - played,
            reviews=reviews,
            metrics=seen,
            stored_hands=STORED_HANDS,
            cards=len(row["cards"]),
            rows=rows,
            sqlite_bytes=store.path.stat().st_size,
            json_bytes=len(json.dumps(row, ensure_ascii=False).encode("utf8")),
            csv_bytes=len(export_csv(row)),
        )
