"""Guard audible focus, in-flight skips and live reduced-motion changes in Edge."""

from .edge import browser_game, start_game
from .presentation_qa import MONITOR, HeadsUp
from .sync_qa import WIRE, click, hold, release

# In headless Edge every target can report focused at once. Model the
# transition of one still-visible window without hiding the table.
FOCUS = """(()=>{
 const Original=window.AudioContext;
 window.AudioContext=class extends Original{
  constructor(...args){super(...args);window.soundCtx=this}
 }
 window.testFocus=value=>{
   Object.defineProperty(document,"hasFocus",{configurable:true,value:()=>value})
   window.dispatchEvent(new Event(value?"focus":"blur"))
 }
})()"""


def run():
    with browser_game(HeadsUp) as (s, browser, url):
        page = browser.new_page(viewport={"width": 1366, "height": 768})
        page.set_default_timeout(12500)
        errors = []
        page.add_init_script("(" + MONITOR + ")();(" + WIRE + ")();" + FOCUS)
        page.on("pageerror", lambda ex: errors.append(str(ex)))
        page.goto(url)
        click(page, "游戏设置")
        page.get_by_role("tab", name="效果").click()
        page.get_by_label("动画速度").select_option("1")
        page.locator(".settings h2 button").click()
        page.wait_for_function("audioLog.loops.length===1")
        page.evaluate("testFocus(false)")
        page.wait_for_function("soundCtx.state==='suspended'")
        assert page.evaluate("!document.hidden")
        muted = page.evaluate("audioLog.hits.length")
        start_game(page)
        page.locator(".rail:empty").wait_for()
        page.wait_for_timeout(360)
        assert page.evaluate("audioLog.hits.length") == muted
        assert page.evaluate("audioLog.loops.length") == 1
        page.evaluate("testFocus(true)")
        page.wait_for_function("soundCtx.state==='running'&&audioLog.loops.length===2")
        page.wait_for_timeout(380)
        assert page.evaluate("audioLog.hits.length") == muted
        assert page.evaluate("audioLog.loops.at(-1)[0]") == 686
        page.locator(".bar .all").click()
        click(page, "确认全下")
        page.locator(".equity").first.wait_for()
        hold(page, "skip", before=True)
        click(page, "跳过演出")
        page.wait_for_function("!!syncQA.resume")
        hits_before = page.evaluate("audioLog.hits.length")
        page.wait_for_function("document.querySelectorAll('.slots .filled').length===3")
        # A later street arriving before the skip reaches the server must
        # not schedule any more reveal animations or flip sounds.
        page.wait_for_timeout(730)
        assert page.locator(".rail > *").count() == 0
        assert not page.evaluate(
            "n => audioLog.hits.slice(n).some(([at])=>at===1.4)", hits_before
        )
        assert page.locator(".slots").get_attribute("aria-label") == "公共牌"
        results = s.game.snapshot()
        release(page)
        page.locator(".end").wait_for()
        assert not page.get_by_text("牌局已更新", exact=False).count()
        assert s.game.snapshot() == results and s.progress.records[0].hands == 1
        assert s.feed.reveal is None
        assert page.evaluate("syncQA.commands.filter(op=>op==='skip').length") == 1
        page.locator(".end .wide").click()

        # The second game tests an OS preference transition while decorations
        # are active. Playwright's clock delivers a steady 16 ms frame cadence
        # even on a busy GPU. adaptive_qa covers the slow-frame path separately.
        page.clock.install()
        start_game(page)
        page.locator(".rail:empty").wait_for()
        page.locator(".bar .all").click()
        click(page, "确认全下")
        # Champion particles are queued when awarding begins. A change in
        # system preferences must drop even future segments of this batch.
        page.locator(".rail .confetti").first.wait_for(state="attached")
        page.emulate_media(reduced_motion="reduce")
        page.locator(".night-air").wait_for(state="detached")
        page.locator(".rail .confetti").first.wait_for(state="detached")
        assert page.locator(".app.decor.shake").count() == 1
        page.emulate_media(reduced_motion="no-preference")
        page.locator(".end").wait_for()
        assert not page.locator(".night-air").count()
        assert page.locator(".confetti").count() == 0
        page.locator(".end .wide").click()
        page.locator(".home .night-air").wait_for()
        assert not errors, errors
        print(
            "Visible-window blur/focus, delayed cross-street skip, live reduced motion OK"
        )


if __name__ == "__main__":
    run()
