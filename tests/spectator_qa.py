"""A real bust-out, a model in flight, then offline fast settlement in Edge."""

import asyncio
from threading import Event

from backend.poker.analysis.review import review
from backend.poker.engine import Game
from backend.poker.session import Session

from .edge import browser_game
from .presentation_qa import MONITOR
from .sync_qa import click
from .workspace import QA


class Knockout(Session):
    def __init__(self, store):
        self.entered, self.cancelled = Event(), Event()
        self.calls = []
        self.local = []
        super().__init__(
            store, decide=self.model, delay=lambda: 0.2, local_choice=self.offline
        )
        self.bot_key = store.set_profile("Mock", "http://127.0.0.1:1/v1", "demo", "")
        store.effects({"speed": 2})

    async def model(self, profile, view):
        self.calls.append((view["hand"], view["actor"]))
        if view["hand"] == 1:
            return ("call" if view["actor"] == 1 else "fold", 0)
        self.entered.set()
        try:
            await asyncio.sleep(9)
        except asyncio.CancelledError:
            self.cancelled.set()
            raise
        raise AssertionError("Fast-forward failed to cancel")

    def offline(self, view, mode, seed):
        self.local.append(mode)
        return self.policy.choose(view, mode, seed)

    def command(self, cmd):
        if cmd["op"] == "new" and cmd["version"] == self.version:
            self.replace(
                Game(
                    dict(
                        stack=1000,
                        small=100,
                        bots=["ai:" + self.bot_key] * 5,
                        interval=2,
                    ),
                    11,
                ),
                new=True,
            )
            return
        super().command(cmd)


def run():
    with browser_game(Knockout) as (s, browser, url):
        page = browser.new_page(viewport=dict(width=1280, height=720))
        page.set_default_timeout(14000)
        page.add_init_script("(" + MONITOR + ")()")
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.goto(url)
        click(page, "新游戏")
        page.locator(".rail:empty").wait_for()
        page.locator(".bar .all").click()
        click(page, "确认全下")
        page.locator(".equity").first.wait_for()
        click(page, "跳过演出")
        page.locator(".end").wait_for()
        assert s.game.seats[0].rank == 6 and len(s.game.alive()) == 5
        click(page, "收藏本手")
        page.locator(".star.kept").wait_for()
        page.screenshot(path=QA / "elimination.png", animations="disabled")
        initial = s.store.journal.stats()
        assert initial["totals"]["hands"] == initial["totals"]["finished"] == 1
        click(page, "继续观战")
        assert s.entered.wait(7)
        assert len(s.calls) == 6
        page.wait_for_timeout(240)
        click(page, "快速结算")
        page.locator(".end .ranking").first.wait_for()
        page.wait_for_function("audioLog.loops.at(-1)[0]===288")
        assert s.cancelled.is_set() and len(s.calls) == 6
        assert len(s.local) > 0 and set(s.local) == {"hard"}
        assert len(s.game.alive()) == 1
        assert sum(v.chips for v in s.game.seats) == 6000
        assert (
            s.store.journal.stats() == initial and not page.locator(".rail>*").count()
        )
        assert len([t for t, rate in page.evaluate("audioLog.loops") if t == 288]) == 1
        click(page, "收藏本手")
        page.locator(".star.kept").wait_for()
        page.locator(".toast").wait_for()
        assert page.locator(".toast").evaluate("""toast=>{
          const a=toast.getBoundingClientRect();
          const b=document.querySelector('.end').getBoundingClientRect();
          return a.left>=b.right || a.right<=b.left || a.bottom<=b.top || a.top>=b.bottom;
        }""")
        page.screenshot(path=QA / "fast-final.png", animations="disabled")
        click(page.locator(".end"), "返回主菜单")
        page.locator("nav .gold:enabled").wait_for()
        stars = s.store.journal.recent()["items"]
        assert len(stars) == 2
        final = s.store.journal.get(stars[0]["id"])
        assert not final["players"][0]["hole"]
        first = review(final, 0)
        assert not first["advice"] or first["advice"]["option"] is None
        assert review(final, first["steps"] - 1, True)["net"] == 0
        assert s.store.journal.stats() == initial
        assert not errors, errors
        print(
            "Elimination, watch, cancellation, fast settlement, final star OK.",
            len(s.local),
            "local hard decisions, spectator career unchanged.",
        )


if __name__ == "__main__":
    run()
