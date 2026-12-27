"""Slow presentation frames without changing the game, wall clock or settings."""

from .edge import browser_game
from .performance_qa import TRACK, PerfTable, click, leave
from .presentation_qa import MONITOR

# Test-only compositor limit. Track the native frame id through rescheduling
# so cancelAnimationFrame really does stop each request.
THROTTLE = """() => {
 const frame = requestAnimationFrame.bind(window);
 const cancel = cancelAnimationFrame.bind(window);
 const scheduled = new Map();
 let id = 0;
 window.slowQA = true;
 window.requestAnimationFrame = fn => {
   const key = ++id;
   const start = performance.now();
   function tick(now) {
     if (window.slowQA && now-start < 40) {
       scheduled.set(key,frame(tick));
       return;
     }
     scheduled.delete(key);
     fn(now);
   }
   scheduled.set(key,frame(tick));
   return key;
 };
 window.cancelAnimationFrame = key => {
    if (scheduled.has(key)) cancel(scheduled.get(key));
    scheduled.delete(key);
 };
}"""


def run():
    with browser_game(PerfTable) as (session, browser, url):
        session.royal = True
        page = browser.new_page(viewport={"width": 1280, "height": 720})
        page.set_default_timeout(22000)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        writes = []
        page.on(
            "request",
            lambda req: (
                writes.append(req.url)
                if req.method == "POST" and req.url.endswith("/api/effects")
                else None
            ),
        )
        page.add_init_script(
            ";".join("(" + body + ")()" for body in (MONITOR, TRACK, THROTTLE))
        )
        page.goto(url)
        click(page, "新游戏")
        page.locator(".app.limited.shake").wait_for()
        page.locator(".rail:empty").wait_for()
        assert not page.locator(".night-air").count()
        assert page.locator(".sky canvas").is_visible()
        click(page, "游戏设置")
        assert (
            page.get_by_role("switch", name="装饰性特效").get_attribute("aria-checked")
            == "true"
        )
        page.locator(".settings h2 button").click()
        page.evaluate("begin()")
        page.locator(".bar .all").click()
        click(page, "确认全下")
        page.locator(".equity:visible").first.wait_for()
        page.locator(".rail .royal:visible").wait_for()
        assert not page.locator(".confetti,.night-air").count()
        assert page.locator(".app.limited.shake").is_visible()
        page.locator(".rail:empty").wait_for()
        result = page.evaluate("finish()")
        assert result["pools"] == list(range(7)), result
        assert (
            result["backwards"] == 0
            and result["lastAmount"] == session.game.seats[0].chips
        )
        assert result["limitedFrames"] > 0
        original = session.version
        page.evaluate("slowQA=false")
        page.wait_for_timeout(800)
        assert page.locator(".app.limited").is_visible()
        page.locator(".app.game.decor").wait_for()
        assert not page.locator(".night-air").count()
        assert not page.locator(".rail>*,.counter").count()
        assert session.version == original and not errors and not writes, (
            errors,
            writes,
        )
        leave(page)
        page.locator(".app.home.decor .night-air").wait_for()
        print(
            "Frame pressure: reduced decorations, correct seven awards, automatic recovery and zero preference writes."
        )


if __name__ == "__main__":
    run()
