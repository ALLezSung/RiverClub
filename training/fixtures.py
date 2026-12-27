"""Fixed public decision points. No opponent hand is part of a fixture."""

from backend.poker.engine import Game


def table(n, stack=20000):
    return Game(
        dict(stack=stack, small=100, interval=20, bots=["normal"] * (n - 1)), 174
    )


def view(g, hole, board=""):
    v = g.view(g.actor)
    v["seats"][g.actor]["hole"] = hole.split()
    if board:
        v["board"] = board.split()
    return v


def river():
    g = table(2)
    while g.street < 3:
        g.act("check" if g.legal()["check"] else "call")
    return g


def examples():
    yield "AA", view(table(8), "As Ah")
    g = table(8)
    g.act("call")
    g.act("raise", 600)
    g.act("raise", 1800)
    for _ in range(5):
        g.act("fold")
    yield "72o_early_multi_raise", view(g, "7h 2s")
    g = river()
    g.act("raise", 400)
    yield "river_nuts", view(g, "As Ks", "Qs Js Ts 3h 5d")
    g = river()
    g.act("allin")
    yield "river_costly_air", view(g, "2d 5s", "9c 4h Jd 8s Kc")
    yield "short_QQ", view(table(2, 1200), "Qh Qd")
    g = table(3, 2000)
    g.hand = 0
    g.dealer = 0
    g.sb, g.bb = 1, 2
    for player, stack in zip(g.seats, [500, 2800, 2700], strict=True):
        player.chips = stack
    g._deal()
    g.act("allin")
    g.act("raise", 1300)
    g.act("call")
    g.act("allin")
    yield "side_short_call", view(g, "Ac Kh", "As 7h 4c")
    g = river()
    g.act("check")
    yield "river_bluff", view(g, "As 3d", "2s 6s 9s Jh 4d")
    g = river()
    g.act("raise", 300)
    yield "river_bluff_catch", view(g, "Kc 3d", "Kd 7c 4h 2s Jd")
    g = table(2)
    for target in (400, 600, 800, 1000):
        g.act("raise", target)
    yield "fivebet", view(g, "As Ac")
    g = river()
    g.act("raise", 800)
    yield "board_tie", view(g, "4s 5s", "Ah Kh Qh Jh Th")
    g = table(3, 1000)
    g.hand = g.dealer = 0
    g.sb, g.bb = 1, 2
    for p, stack in zip(g.seats, (1100, 300, 1600), strict=True):
        p.chips = stack
    g._deal()
    g.act("call")
    g.act("allin")
    g.act("call")
    yield "not_reopened", view(g, "Qh Qc")
    g = table(4, 1000)
    g.hand = g.dealer = 0
    g.sb, g.bb = 1, 2
    for p, stack in zip(g.seats, (300, 400, 1600, 1700), strict=True):
        p.chips = stack
    g._deal()
    g.act("call")
    g.act("allin")
    g.act("allin")
    g.act("call")
    yield "cumulative", view(g, "Ad Ac")
    yield "forced_hu", view(table(2, 200), "3s 2d")
    g = table(8, 2000)
    g.act("allin")
    yield "behind_QQ", view(g, "Qs Qd")
    g = table(3, 1000)
    g.hand = g.dealer = 0
    g.sb, g.bb = 1, 2
    for p, stack in zip(g.seats, (2798, 101, 101), strict=True):
        p.chips = stack
    g._deal()
    yield "short_blinds", view(g, "As Js")


def panels(n=64):
    """Frozen price/position mixtures, independent of any strategy under test."""
    from random import Random

    rng = Random(21834)
    for seed in range(n):
        count = (2, 6, 8)[seed % 3]
        stack = (2000, 8000, 20000, 30000)[(seed // 3) % 4]
        g = Game(
            dict(stack=stack, small=100, interval=20, bots=["normal"] * (count - 1)),
            seed + 1745,
        )
        while not g.done:
            yield g.view(g.actor)
            lgl = g.legal()
            moves = ["check" if lgl["check"] else "call"] * 6
            if lgl["fold"]:
                moves += ["fold"] * 2
            if lgl["minimum"]:
                moves += ["raise"] * (2 if g.nbet < 2 else 1)
            move = rng.choice(moves)
            amount = 0
            if move == "raise":
                size = rng.choice([1 / 3, 0.66, 1, 1.25])
                amount = max(
                    lgl["minimum"],
                    min(
                        lgl["maximum"],
                        g.top
                        + round((sum(s.paid for s in g.seats) + lgl["call"]) * size),
                    ),
                )
            g.act(move, amount)
