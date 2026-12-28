"""Run python -m tests.replay_sync_qa to exercise delayed and failed review requests."""

from backend.poker.analysis.archive import capture
from backend.poker.engine import Game
from backend.poker.session import Session

from .edge import browser_game
from .sync_qa import click


class ReviewHand(Session):
    def __init__(self, store):
        super().__init__(store)
        store.effects({"speed": 2})
        g = Game({"small": 100, "stack": 200, "interval": 20, "bots": ["normal"]}, 1)
        assert g.actor == 0
        g.act("allin")
        store.journal.star("sync", capture(g))


# Hold one complete response without blocking the next request, or reject
# just that fetch. The hand, advice and perspective all come from the server.
WIRE = """(() => {
  const send = window.fetch.bind(window);
  const q = window.reviewQA = {};
  window.fetch = async (input, init) => {
    const url = new URL(input instanceof Request ? input.url : input, location.href);
    if (url.pathname !== "/api/review/sync" || !q.next) return send(input, init);
    const mode = q.next;
    q.next = null;
    if (mode === "reject") throw new Error("复盘请求中断");
    const response = await send(input, init);
    const body = await response.text();
    await new Promise(resolve => { q.resume = resolve; });
    return new Response(body, {status: response.status, headers: response.headers});
  };
})()"""


def hold(page):
    page.evaluate("reviewQA.next = 'hold'")


def release(page):
    page.evaluate("""async () => {
        reviewQA.resume();
        reviewQA.resume = null;
        await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
    }""")


def ready(page, step):
    page.locator('.review-stage[aria-busy="false"] .scene canvas').wait_for()
    assert page.locator(".review-controls b").inner_text() == f"{step} / 6"
    assert page.get_by_label("复盘进度").input_value() == str(step - 1)


def run():
    with browser_game(ReviewHand) as (session, browser, url):
        page = browser.new_page(viewport={"width": 1280, "height": 720})
        page.set_default_timeout(8000)
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.add_init_script(WIRE)
        page.goto(url)
        page.locator("nav .gold:enabled").wait_for()
        click(page, "玩家档案")
        page.get_by_role("tab", name="历史对局").click()
        page.evaluate("reviewQA.next = 'reject'")
        click(page, "复盘")
        alert = page.get_by_role("alert")
        alert.wait_for()
        assert page.locator(".review-controls .gold").is_disabled()
        click(page, "重试")
        ready(page, 1)
        page.evaluate("window.firstCanvas = document.querySelector('.scene canvas')")
        advice = page.locator(".local-ref b").inner_text()
        slider = page.get_by_label("复盘进度")

        # The old river must not appear at step one even for a slow rewind.
        slider.press("End")
        ready(page, 6)
        assert page.locator(".slots .filled").count() == 5
        hold(page)
        slider.press("Home")
        page.wait_for_function("!!reviewQA.resume")
        assert not page.locator(".review-stage:visible, .review-notes").count()
        assert page.locator(".review-controls .gold").is_disabled()
        slider.press("ArrowRight")
        ready(page, 2)
        assert page.locator(".shown").count() == 1
        release(page)
        ready(page, 2)
        assert page.locator(".shown").count() == 1

        # A failed seek cannot leave a stale board or a stuck playback button.
        page.evaluate("reviewQA.next = 'reject'")
        click(page, "上一步")
        alert.wait_for()
        assert not page.locator(".review-stage:visible, .review-notes").count()
        assert page.locator(".review-controls .gold").is_disabled()
        click(page, "重试")
        ready(page, 1)

        # A delayed omniscient reply must not restore an old perspective.
        hold(page)
        click(page, "全知视角")
        page.wait_for_function("!!reviewQA.resume")
        click(page, "全知视角")
        ready(page, 1)
        release(page)
        assert not page.locator(".shown, .opponent-list").count()
        click(page, "全知视角")
        ready(page, 1)
        assert page.locator(".shown").count() == 1
        assert page.locator(".local-ref b").inner_text() == advice
        hold(page)
        click(page, "全知视角")
        page.wait_for_function("!!reviewQA.resume")
        assert not page.locator(".shown, .opponent-list").count()
        release(page)
        ready(page, 1)
        assert page.locator(".local-ref b").inner_text() == advice

        # Pausing an in-flight final step must not restart the hand.
        slider.press("End")
        ready(page, 6)
        click(page, "上一步")
        ready(page, 5)
        hold(page)
        click(page, "播放")
        page.wait_for_function("!!reviewQA.resume")
        click(page, "暂停")
        release(page)
        ready(page, 6)
        assert page.evaluate("firstCanvas === document.querySelector('.scene canvas')")
        assert (
            session.game is None
            and session.store.journal.stats()["totals"]["hands"] == 0
        )
        page.keyboard.press("Escape")
        page.locator(".profile-page").wait_for()
        page.keyboard.press("Escape")
        page.locator(".profile-page").wait_for(state="detached")
        assert page.locator("nav button:focus").inner_text().strip() == "玩家档案"
        assert not errors, errors
        print("Replay seek ordering, retry, immediate masking and final pause passed.")


if __name__ == "__main__":
    run()
