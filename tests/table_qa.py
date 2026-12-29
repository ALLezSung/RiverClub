"""Exercise real seat states, the stationary playing surface and the live HUD."""

from backend.poker.engine import Game
from backend.poker.session import Session
from backend.poker.tournament import Progress

from .chips_qa import TRACK
from .edge import browser_game, start_game
from .performance_qa import click, leave, passive
from .visual_qa import MEASURE
from .workspace import QA, SIZES


class River(Session):
    """A legal knockout, then reach the hero with a bet and a call on the river."""

    def command(self, cmd):
        if cmd.get("op") != "new" or cmd["version"] != self.version:
            return super().command(cmd)
        g = Game(dict(stack=20_000, small=100, interval=20, bots=["normal"] * 7), 197)
        progress = Progress.begin(g)
        while not g.done:
            g.act("allin" if g.actor in (1, 5) else "fold")
        progress.finish(g)
        assert g.seats[5].rank == 8
        g.start()
        progress.next_hand()
        bets = {0: 650, 1: 1050, 3: 2450}
        while g.street < 3 or g.actor != 0:
            legal = g.legal()
            if g.actor in (2, 4) and legal["fold"]:
                g.act("fold")
            elif g.actor == 6 and g.street in bets and not g.seats[6].bet:
                g.act("raise", bets[g.street])
            else:
                g.act("check" if legal["check"] else "call")
        self.replace(Game.restore(g.snapshot()), progress=progress)


HEADER = """() => {
  const hud = document.querySelector('.hud');
  const actions = [...hud.querySelectorAll('button')];
  const rects = actions.map(b=>b.getBoundingClientRect());
  const near = (a,b)=> Math.abs(a-b)<1;
  const gap = rects[1].left - rects[0].right;
  const right = hud.getBoundingClientRect().right - parseFloat(getComputedStyle(hud).paddingRight);
  return gap>0 && near(rects.at(-1).right,right) &&
     actions.every(b=>b.title && b.querySelector('svg') && !b.innerText.trim()) &&
     rects.every((r,i)=>near(r.width, r.height) && near(r.width,rects[0].width) &&
         near(r.y,rects[0].y) && (!i || near(r.left-rects[i-1].right,gap)));
}"""


def press_edge(page, button):
    """Releasing a held click near the top edge used to miss the moving button."""
    initial = button.bounding_box()
    button.hover()
    page.mouse.move(initial["x"] + initial["width"] / 2, initial["y"] + 1.5)
    page.mouse.down()
    try:
        assert button.evaluate(
            """el => el.matches(':active') && getComputedStyle(el).transform === 'none'
                && !el.getAnimations().length"""
        )
        assert button.bounding_box() == initial
    finally:
        page.mouse.up()


def inspector(page):
    pending = []
    page.route("**/api/seats/5?*", pending.append, times=1)
    info = page.locator(".out .info")
    assert page.locator('.info svg[shape-rendering="crispEdges"]').count() == 7
    press_edge(page, info)
    dialog = page.get_by_role("dialog")
    page.locator('.stats-list[aria-busy="true"]').wait_for()
    assert dialog.evaluate("el => getComputedStyle(el).animationName") == "none"
    initial = dialog.bounding_box()
    assert initial and len(pending) == 1
    pending[0].continue_()
    page.locator('.stats-list[aria-busy="false"]').wait_for()
    assert dialog.bounding_box() == initial
    assert page.locator(".stats-list dd").all_inner_texts()[:3] == [
        "0",
        "0.00 BB",
        "0.0%",
    ]
    # A slow reveal stays explicit, does not queue duplicate requests, and
    # cannot steal focus or reveal another seat when its reply arrives late.
    hidden = []
    hidden_path = "**/api/seats/*?*hidden=true*"
    page.route(hidden_path, hidden.append)
    reveal = page.get_by_role("button", name="显示隐藏信息")
    press_edge(page, reveal)
    page.locator('.seat-info .wide[aria-busy="true"]').wait_for()
    assert reveal.is_disabled() and dialog.bounding_box() == initial
    page.keyboard.press("Enter")
    close = page.get_by_label("关闭详情")
    press_edge(page, close)
    dialog.wait_for(state="detached")
    assert info.evaluate("el => el===document.activeElement")
    page.locator(".info").first.click()
    page.locator('.stats-list[aria-busy="false"]').wait_for()
    assert len(hidden) == 1
    with page.expect_response(hidden_path) as old:
        hidden[0].continue_()
    assert set(old.value.json()) == {"mode", "style"}
    assert not page.locator(".revealed").count()
    assert close.evaluate("el => el===document.activeElement")
    page.keyboard.press("Escape")
    info.click()
    page.locator('.stats-list[aria-busy="false"]').wait_for()
    assert len(hidden) == 1 and reveal.is_enabled()
    page.unroute(hidden_path)
    page.route(hidden_path, lambda route: route.fulfill(status=503), times=1)
    press_edge(page, reveal)
    retry = page.get_by_role("button", name="读取失败，点击重试")
    retry.wait_for()
    assert dialog.bounding_box() == initial and not page.locator(".revealed").count()
    press_edge(page, retry)
    page.locator(".revealed").wait_for()
    assert close.evaluate("el => el===document.activeElement")
    assert dialog.bounding_box() == initial
    page.keyboard.press("Escape")
    dialog.wait_for(state="detached")
    assert info.evaluate("el => el===document.activeElement")


def check_static(page):
    assert not page.locator(".night-air").count()
    sky = page.locator(".sky canvas")
    initial = sky.bounding_box()
    for x, y in ((3, 130), (1240, 690), (620, 311), (13, 271)):
        page.mouse.move(x, y, steps=4)
        assert sky.bounding_box() == initial
        assert sky.evaluate("e => getComputedStyle(e).transform") == "none"
    assert not page.locator(".sky").evaluate(
        "e => e.getAnimations({subtree:true}).length"
    )


def run():
    with browser_game(River, delay=lambda: 0.22, local_choice=passive) as (
        s,
        browser,
        url,
    ):
        page = browser.new_page(viewport=dict(width=1280, height=720))
        page.set_default_timeout(8000)
        page.add_init_script(f"({TRACK})()")
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(url)
        page.locator(".home .night-air").wait_for()
        assert "本地单机" not in page.locator("footer").inner_text()
        page.mouse.move(24, 212)
        page.wait_for_function(
            "!!document.querySelector('.sky canvas').style.transform"
        )
        start_game(page)
        page.locator(".scene canvas").wait_for()
        page.evaluate("document.fonts.ready")
        assert page.locator(".hud .metric small").all_inner_texts() == [
            "手数",
            "盲注",
            "初始筹码",
        ]
        assert page.locator(".hud button").evaluate_all(
            "bs=>bs.map(b=>b.ariaLabel)"
        ) == ["快速静音", "游戏设置", "保存游戏", "回到主菜单"]
        assert page.locator(".street").inner_text() == "河牌圈"
        assert page.locator(".seat.fold").count() == 2
        assert page.locator(".seat.out .identity b").inner_text() == "淘汰 · #8"
        assert page.locator(".out .departed").is_visible()
        assert not page.locator(".out .chips,.out .backs,.fold .departed").count()
        assert page.locator(".seat.out img").evaluate(
            "el=>el.complete && el.naturalWidth>0"
        )
        assert page.locator(".seat .avatar").evaluate_all(
            "imgs=>new Set(imgs.map(i=>i.src)).size===8"
        )
        initial = s.game.snapshot()
        check_static(page)
        inspector(page)
        mute = page.get_by_role("button", name="快速静音")
        for state in ("true", "false"):
            mute.click()
            assert mute.get_attribute("aria-pressed") == state
        click(page, "游戏设置")
        page.get_by_role("tab", name="效果").click()
        for _ in range(2):
            page.get_by_role("switch", name="装饰性特效").click()
            check_static(page)
        page.keyboard.press("Escape")
        click(page, "回到主菜单")
        click(page, "继续游戏")
        assert s.game.snapshot() == initial
        for w, h in SIZES:
            page.set_viewport_size(dict(width=w, height=h))
            page.mouse.move(10, 120)
            page.wait_for_function("document.fonts.status==='loaded'")
            assert page.evaluate(HEADER), w
            assert not (issues := page.evaluate(MEASURE)), (w, issues)
            if w in (1280, 1920):
                page.locator(".slots i").nth(3).hover()
                page.wait_for_timeout(225)
                page.screenshot(path=QA / f"river-{w}.png", animations="disabled")
        page.emulate_media(reduced_motion="reduce")
        page.locator(".slots i").first.hover()
        assert page.locator(".slots img").first.evaluate(
            "el=>getComputedStyle(el).transitionDuration==='0s'"
        )
        assert not errors and s.game.snapshot() == initial, errors
        # The hero calls 2,450. The flight must also include all three
        # denominations (2 thousand, 4 hundred and 2 twenty-five chips).
        page.locator(".moves .mint").click()
        page.wait_for_function("flights.length>0")
        assert page.evaluate(
            "[flights[0].length, new Set(flights[0].map(call=>call[0])).size]"
        ) == [8, 3]
        assert [3, 0, "Call", 2450] in s.game.events and not errors
        page.locator(".bar .result").wait_for()
        click(page, "收藏本手")
        page.locator(".star.kept").wait_for()
        leave(page)
        # Favorites store no final rank for players absent at the start.
        # An empty seat on the replay must not become a fresh knockout.
        page.set_viewport_size(dict(width=1280, height=720))
        click(page, "玩家档案")
        page.get_by_role("tab", name="历史对局").click()
        click(page, "复盘")
        page.locator(".review-stage .scene canvas").wait_for()
        assert page.locator(".absent .identity b").inner_text() == "未参与"
        assert not page.locator(".out,.departed").count()
        check_static(page)
        assert not errors, errors
        print(
            "Static play, responsive HUD, knockout, fold, no-motion stats and confirmations passed."
        )


if __name__ == "__main__":
    run()
