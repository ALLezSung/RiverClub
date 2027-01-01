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
  const q = window.reviewQA = {requests: []};
  window.fetch = async (input, init) => {
    const url = new URL(input instanceof Request ? input.url : input, location.href);
    if (!url.pathname.startsWith("/api/review/") || url.pathname.endsWith("/close"))
      return send(input, init);
    q.requests.push(Number(url.searchParams.get("step")));
    if (!q.next) return send(input, init);
    const mode = q.next;
    q.next = null;
    if (mode === "reject") throw new Error("复盘请求中断");
    if (mode === "wrong") {
      url.searchParams.set("step", "5");
      return send(url, init);
    }
    const response = await send(input, init);
    const body = await response.text();
    await new Promise(resolve => { q.resume = resolve; });
    if (mode === "lateReject") throw new Error("已过期的错误");
    return new Response(body, {status: response.status, headers: response.headers});
  };
})()"""

# Observe every React commit, including an intermediate blank that a final
# screenshot or a fast local response would miss. The synthetic hand reveals
# both players on step two; the board and payout advance independently.
WATCH = """() => {
  const q = reviewQA, one = s => document.querySelector(s);
  const stage = one('.review-stage'), notes = one('.review-notes');
  const hand = one('.hole').innerHTML;
  q.issues = [];
  q.watch = new MutationObserver(() => {
    if (one('.scene canvas') !== firstCanvas || one('.review-notes') !== notes ||
        one('.review-stage') !== stage || !stage.checkVisibility({visibilityProperty:true}) ||
        !notes.checkVisibility({visibilityProperty:true}))
      q.issues.push('table or notes disappeared');
    const n = parseInt(one('.review-controls b').innerText);
    const board = stage.querySelectorAll('.slots .filled').length;
    if (!n) {
      if (board || one('.shown,.pot,.win,.out,.best,.active,.chips,.wager,.review-notes dl') ||
          one('.hole')?.innerHTML !== hand || stage.querySelectorAll('.seat').length !== 2)
        q.issues.push('unconfirmed hand');
      return;
    }
    if (board !== [0,0,3,4,5,5][n-1] || !!one('.seat.win') !== (n === 6) ||
        notes.textContent.includes('实际净盈亏') !== (n === 6) ||
        n !== 6 && one('.review-head strong').textContent.includes(' BB'))
      q.issues.push('step ' + n + ' out of sync');
    if (one('.review-head [aria-pressed]').ariaPressed === 'false' &&
        (one('.opponent-list') || n === 1 && one('.shown')))
      q.issues.push('opponent revealed');
  });
  q.watch.observe(one('.reviewer'),{subtree:true,childList:true,attributes:true,characterData:true});
}"""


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
    assert page.locator(".slots .filled").count() == [0, 0, 3, 4, 5, 5][step - 1]
    if step in (1, 6):
        assert page.locator(".review-controls .slider-rail").evaluate(
            """(rail, full) => rail.firstElementChild.getBoundingClientRect().width ===
                (full ? rail.getBoundingClientRect().width : 0)""",
            step == 6,
        )


def check_layout(page, seats=2):
    # Only the fixed layout survives, including when the opening frame
    # first arrived in omniscient mode. No future facts in the hidden DOM.
    assert page.locator(".review-stage .scene canvas").is_visible()
    assert page.locator(".seat .avatar").count() == seats
    assert page.locator(".hole .playing-card").count() == 2
    assert page.locator(".seat .identity b,.seat .act").all_inner_texts() == ["—"] * (
        seats * 2
    )
    assert not page.locator(
        ".slots .filled,.shown,.pot,.wager,.chips,.active,.out,.win,.best,"
        ".review-notes dl,.local-ref,.opponent-list"
    ).count()
    assert page.locator(".backs img").evaluate_all(
        "images=>images.every(img=>img.alt==='暗牌')"
    )
    assert not page.locator(".street").inner_text()
    assert not page.locator(".status").inner_text()
    assert " BB" not in page.locator(".review-head strong").inner_text()
    assert page.locator(".review-controls .gold").is_disabled()


def folded_showdown(page, session):
    game = Game(dict(small=100, stack=2000, interval=20, bots=["normal"] * 2), 8)
    while not game.done:
        legal = game.legal()
        if game.actor == 1 and legal["fold"]:
            game.act("fold")
        else:
            game.act("check" if legal["check"] else "call")
    assert game.show and game.seats[1].folded
    session.store.journal.star("folded", capture(game))
    page.keyboard.press("Escape")
    page.locator(".saved-hand").first.wait_for()
    hold(page)
    page.get_by_role("button", name="复盘", exact=True).first.click()
    page.wait_for_function("!!reviewQA.resume")
    click(page, "全知视角")
    page.locator(".scene canvas").wait_for()
    release(page)
    assert page.locator(".shown").count() == 2
    page.get_by_label("复盘进度").press("End")
    page.get_by_text("实际净盈亏", exact=True).wait_for()
    assert page.locator(".shown").count() == 2
    hold(page)
    click(page, "上一步")
    page.wait_for_function("!!reviewQA.resume")
    check_layout(page, 3)
    page.get_by_label("复盘进度").press("End")
    release(page)
    assert page.locator(".shown").count() == 2
    hold(page)
    click(page, "全知视角")
    page.wait_for_function("!!reviewQA.resume")
    assert not page.locator(".fold .playing-card,.opponent-list").count()
    assert page.locator(".shown").count() == 1
    release(page)
    page.locator('.review-stage[aria-busy="false"]').wait_for()
    assert page.locator(".shown").count() == 1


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
        page.evaluate(WATCH)
        advice = page.locator(".local-ref b").inner_text()
        slider = page.get_by_label("复盘进度")
        assert page.evaluate("reviewQA.requests") == [0, 0]
        assert page.locator(".turn-mark").count() == 1
        assert page.locator(".turn-mark").get_attribute("aria-current") == "step"
        assert " BB" not in page.locator(".review-head strong").inner_text()

        # Holding a forward response keeps the last confirmed frame intact.
        hold(page)
        click(page, "下一步")
        page.wait_for_function("!!reviewQA.resume")
        assert page.locator(".review-controls b").inner_text() == "1 / 6"
        assert page.locator(".review-stage .scene canvas").is_visible()
        assert page.locator(".local-ref b").inner_text() == advice
        assert not page.locator(".shown,.review-message").count()
        release(page)
        ready(page, 2)

        # A visited frame is immediate. An unseen rewind sheds all future
        # data before the response arrives, even if the user seeks again.
        slider.press("End")
        ready(page, 6)
        page.get_by_role("button", name="第 1 步 · 你的行动").click()
        ready(page, 1)
        assert not page.locator(".shown,.seat.win,.seat.out,.best").count()
        slider.press("End")
        ready(page, 6)
        assert page.evaluate("reviewQA.requests") == [0, 0, 1, 5]
        hold(page)
        click(page, "上一步")
        page.wait_for_function("!!reviewQA.resume")
        check_layout(page)
        slider.press("Home")
        ready(page, 1)
        slider.press("ArrowRight")
        ready(page, 2)
        assert page.locator(".shown").count() == 1
        release(page)
        ready(page, 2)
        assert page.locator(".shown").count() == 1

        # A failed seek cannot leave a stale board or a stuck playback button.
        slider.press("End")
        ready(page, 6)
        page.evaluate("reviewQA.next = 'reject'")
        click(page, "上一步")
        alert.wait_for()
        check_layout(page)
        click(page, "重试")
        ready(page, 5)
        page.evaluate("reviewQA.next = 'wrong'")
        click(page, "上一步")
        alert.wait_for()
        check_layout(page)
        click(page, "重试")
        ready(page, 4)
        slider.press("Home")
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

        # The old perspective's cache is gone. Home cancels a pending End,
        # even when no intermediate response was painted by the browser.
        hold(page)
        slider.press("End")
        page.wait_for_function("!!reviewQA.resume")
        slider.press("Home")
        ready(page, 1)
        release(page)
        ready(page, 1)
        assert not page.locator(".shown").count()
        # A delayed failure for A must not erase a newer successful A.
        page.evaluate("reviewQA.next = 'lateReject'")
        slider.press("ArrowRight")
        page.wait_for_function("!!reviewQA.resume")
        slider.press("Home")
        slider.press("ArrowRight")
        ready(page, 2)
        release(page)
        ready(page, 2)
        assert not alert.count()
        slider.press("Home")
        for step in range(2, 6):
            click(page, "下一步")
            ready(page, step)

        # Pausing an in-flight final step must not restart the hand.
        hold(page)
        click(page, "播放")
        page.wait_for_function("!!reviewQA.resume")
        click(page, "暂停")
        release(page)
        ready(page, 6)
        assert page.get_by_role("button", name="重播").is_visible()
        # Scrub with real pointer input, then play all steps from the cache.
        count = page.evaluate("reviewQA.requests.length")
        rail = page.locator(".review-controls .slider-rail").bounding_box()
        x, y = rail["x"], rail["y"] + rail["height"] / 2
        page.mouse.move(x + rail["width"], y)
        page.mouse.down()
        page.mouse.move(x - 2, y, steps=20)
        page.mouse.up()
        ready(page, 1)
        click(page, "播放")
        page.get_by_text("实际净盈亏", exact=True).wait_for()
        ready(page, 6)
        assert page.evaluate("reviewQA.requests.length") == count
        assert not page.evaluate("reviewQA.issues")
        page.evaluate("reviewQA.watch.disconnect()")
        assert page.evaluate("firstCanvas === document.querySelector('.scene canvas')")
        folded_showdown(page, session)
        hold(page)
        click(page, "全知视角")
        page.wait_for_function("!!reviewQA.resume")
        page.keyboard.press("Escape")
        page.locator(".profile-page").wait_for()
        release(page)
        assert not page.locator(".reviewer,.opponent-list").count()
        assert (
            session.game is None
            and session.store.journal.stats()["totals"]["hands"] == 0
            and not session.store.saves()
        )
        page.keyboard.press("Escape")
        page.locator(".profile-page").wait_for(state="detached")
        assert page.locator("nav button:focus").inner_text().strip() == "玩家档案"
        assert not errors, errors
        print("Replay seek ordering, retry, immediate masking and final pause passed.")


if __name__ == "__main__":
    run()
