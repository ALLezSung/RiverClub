"""Edge checks for ordinary river showdowns, stale payouts and forced all-ins."""

from backend.poker.engine import Game
from backend.poker.session import Session
from backend.poker.tournament import Progress

from .edge import browser_game, start_game
from .performance_qa import click, leave, passive
from .presentation_qa import MONITOR
from .scenarios import royal_table
from .sync_qa import WIRE


class RevealHands(Session):
    case = "river"

    def __init__(self, store):
        super().__init__(store, delay=lambda: 0.15, local_choice=passive)
        store.effects({"speed": 0.5})

    def command(self, cmd):
        if cmd.get("op") != "new" or cmd.get("version") != self.version:
            return super().command(cmd)
        if self.case == "refund":
            g = Game(
                {"small": 100, "stack": 1000, "interval": 20, "bots": ["normal"]}, 1
            )
            g.act("fold")
            g.start()
            g.act("allin")
            assert g.actor == 0 and g.legal()["maximum"] == 900
            self.replace(g, progress=Progress.restore(g, None))
            return
        if self.case == "blinds":
            g = Game({"small": 100, "stack": 200, "interval": 1, "bots": ["normal"]}, 1)
            g.act("fold")
            # Next hand: 300/100 facing 150/300, so only blind posts are possible.
            self.replace(g, progress=Progress.restore(g, None))
            return
        multi = self.case == "split"
        g = (
            royal_table(4)
            if multi
            else Game(
                {"small": 100, "stack": 20000, "interval": 20, "bots": ["normal"]}, 1
            )
        )
        while g.street < 3:
            g.act("check" if g.legal()["check"] else "call")
        if multi:
            g.act("allin")
            g.act("allin")
        else:
            g.act("raise", 400)
        assert g.actor == 0
        self.replace(g)


# Inspect visible output during the entire interval, including a star response
# which advances the revision but must not interrupt the current presentation.
WATCH = """() => {
  const probe = window.revealQA = {active:true, samples:0, failures:[]};
  function inspect() {
    if (!probe.active) return;
    const cards = [...document.querySelectorAll('.shown img')];
    if (cards.some(el => getComputedStyle(el).visibility === 'hidden')) {
      probe.samples++;
      const stacks = [...document.querySelectorAll('.identity b')].map(e => e.innerText);
      const acts = [...document.querySelectorAll('.seat .act')].map(e => e.innerText);
      if (document.querySelector('.win,.out,.counter,.result,.end,.best,.awarding') ||
          stacks.join('/') !== '19,400/19,400' || acts.join('/') !== 'Call/Bet' ||
          document.querySelector('.status').innerText.includes('+')) {
        probe.failures.push({stacks, acts, text:document.querySelector('.bar').innerText});
      }
    }
    requestAnimationFrame(inspect);
  }
  requestAnimationFrame(inspect);
}"""


def river(page, session, skip):
    start_game(page)
    page.locator(".scene canvas").wait_for()
    page.evaluate(WATCH)
    page.locator(".moves .mint").click()
    page.wait_for_function("revealQA.samples >= 2")
    if skip:
        click(page, "跳过演出")
    else:
        click(page, "收藏本手")
        page.locator(".star.kept").wait_for()
        page.locator(".pot.awarding").wait_for()
    page.locator(".bar .result").wait_for()
    page.locator(".rail:empty").wait_for()
    page.wait_for_function("!document.querySelector('.counter,.pot.awarding')")
    failures = page.evaluate(
        "() => { revealQA.active = false; return revealQA.failures }"
    )
    assert not failures, failures[:1]
    assert page.locator(".shown img:visible").count() == 2
    assert page.locator(".seat.win").count() > 0
    assert page.locator(".identity b").all_inner_texts() == [
        f"{s.chips:,}" for s in session.game.seats
    ]
    assert session.progress.records[0].hands == 1
    leave(page)


def split_and_reconnect(page, session, url):
    session.case = "split"
    start_game(page)
    page.locator(".bar .all").click()
    click(page, "确认全下")
    page.locator(".pot.awarding[data-pool='0']").wait_for()
    assert len(session.game.pots) == 3
    first = session.game.pots[0]["amount"] // 4
    assert page.locator(".self .act").inner_text().startswith(f"+{first:,} ")
    assert not page.locator(".bar .result").count()
    page.locator(".self.credited").wait_for()
    assert page.locator(".seat.win").count() == 4
    total = sum(p["amount"] for p in session.game.pots)
    paid = session.game.pots[0]["amount"]
    assert page.locator(".payout-total").inner_text() == f"已派发 {paid:,} / {total:,}"
    page.locator(".pot.awarding[data-pool='1']").wait_for()
    second = session.game.pots[1]["amount"] // 3
    assert page.locator(".self .act").inner_text().startswith(f"+{second:,} ")
    assert page.locator(".seat.win").count() == 3
    assert page.locator(".seat.paid .act").inner_text() == f"已获 +{first:,}"
    assert page.locator(".pot.paid").count() == 1
    assert not page.locator(".bar .result").count()
    # A second client skips locally and deals the next hand while this
    # connection is down. The snapshot must remove the previous counters.
    page.evaluate("syncQA.socket.close()")
    page.locator(".toast:has-text('连接中断')").wait_for()
    response = page.request.post(
        url + "/api/play", data={"op": "next", "version": session.version}
    )
    assert response.ok, response.text()
    page.locator('.table[data-hand="2"]').wait_for()
    assert not page.locator(".counter,.rail>*,.pot.awarding").count()
    assert not page.locator(".credited,.receiving,.paid").count()
    leave(page)


def short_call(page, session):
    session.case = "refund"
    start_game(page)
    page.locator(".bar .all").click()
    click(page, "确认全下")
    page.locator(".rail .all-in:visible").wait_for()
    page.locator(".rail .refund:visible").wait_for()
    assert "退回 200" in page.locator(".rail .refund").inner_text()
    assert not page.locator(".rail .all-in:visible").count()
    assert session.game.pots[0]["amount"] == 1800
    click(page, "跳过演出")
    page.wait_for_function("!document.querySelector('.equity,.rail>*,.counter')")
    leave(page)


def forced_blinds(page, session):
    session.case = "blinds"
    start_game(page)
    page.locator(".result").wait_for()
    page.evaluate("audioLog.hits.length = 0")
    click(page, "下一手")
    page.locator(".rail .all-in:visible").wait_for()
    assert session.feed.reveal == 0 and len(session.game.events) == 2
    assert "升盲" in page.locator(".rail .all-in").inner_text()
    assert not page.locator(".shown img:visible,.equity:visible").count()
    page.locator(".equity:visible").first.wait_for()
    assert page.evaluate("audioLog.hits.filter(e => e[0] === 2.4).length") == 1
    click(page, "跳过演出")
    page.wait_for_function("!document.querySelector('.equity,.rail>*,.counter')")
    assert session.feed.reveal is None and session.progress.closed == 2


def run():
    with browser_game(RevealHands) as (session, browser, url):
        errors = []
        page = browser.new_page(viewport={"width": 1280, "height": 720})
        page.on("pageerror", lambda err: errors.append(str(err)))
        page.set_default_timeout(12000)
        page.add_init_script("(" + MONITOR + ")();(" + WIRE + ")()")
        page.goto(url)
        page.locator("nav .gold:enabled").wait_for()
        river(page, session, skip=False)
        river(page, session, skip=True)
        split_and_reconnect(page, session, url)
        short_call(page, session)
        forced_blinds(page, session)
        assert not errors, errors
        print(
            "Half-speed showdown, star, skip, split, reconnect, short-call refund and blind shove passed."
        )


if __name__ == "__main__":
    run()
