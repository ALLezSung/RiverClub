"""Tournament setup, immediate preferences and the private seat inspector."""

from backend.poker.engine.settings import LOCAL_MODES, STYLES

from .edge import browser_game
from .sync_qa import exit_game, menu
from .workspace import QA, SIZES

PANEL = """(dialog, fit) => {
    const issues = []
    const tabs = dialog.querySelector('.tabs')
    const contents = dialog.querySelector('.settings-fields,.options')
    const frame = [dialog, tabs].filter(Boolean).flatMap(el => {
        const r = el.getBoundingClientRect()
        return [r.x,r.y,r.width,r.height]
    })
    if (contents.scrollWidth > contents.clientWidth) issues.push('horizontal overflow')
    if (fit && contents.scrollHeight > contents.clientHeight) issues.push('vertical overflow')
    for (const el of dialog.querySelectorAll('button,select,input')) {
        if (!fit) el.scrollIntoView({block:'nearest'})
        const r = el.getBoundingClientRect()
        const target = document.elementFromPoint(r.x+r.width/2, r.y+r.height/2)
        if (!el.contains(target)) issues.push('blocked '+(el.ariaLabel || el.innerText))
    }
    return {frame,issues}
}"""


def check_panels(page, *, new_game=False):
    dialog = page.locator("article.settings")
    page.evaluate("document.fonts.ready")
    dialog.evaluate("el => Promise.all(el.getAnimations().map(a => a.finished))")
    for w, h in [*SIZES, (960, 540), (390, 720)]:
        page.set_viewport_size(dict(width=w, height=h))
        frame = None
        for name in ["新游戏"] if new_game else ["效果", "音效", "存档"]:
            if new_game:
                assert not dialog.get_by_role("tab").count()
            else:
                page.get_by_role("tab", name=name, exact=True).click()
                page.get_by_role("tabpanel", name=name, exact=True).wait_for()
                assert not dialog.locator(".fields,.bots,.add-model").count()
            result = dialog.evaluate(PANEL, (w, h) in SIZES)
            assert not result["issues"], (w, name, result)
            assert frame is None or frame == result["frame"], (w, name, result)
            frame = result["frame"]
            assert "更改即时生效" not in dialog.inner_text()
    page.set_viewport_size(dict(width=1280, height=720))


def check_autosave(page, session):
    page.get_by_role("tab", name="存档", exact=True).click()
    toggle = page.get_by_role("switch", name="自动保存")
    interval = page.get_by_label("保存间隔", exact=True)
    assert toggle.get_attribute("aria-checked") == "true"
    assert interval.input_value() == "1"
    interval.press("End")
    assert interval.input_value() == "100"
    interval.press("Home")
    for _ in range(4):
        interval.press("ArrowRight")
    assert interval.input_value() == "5"
    toggle.click()
    assert interval.is_disabled()
    page.wait_for_function(
        """async()=>{const p=(await(await fetch('/api/menu')).json()).effects
        return !p.autosave && p.save_interval===5}"""
    )
    page.reload()
    menu(page)
    page.get_by_role("button", name="游戏设置").click()
    page.get_by_role("tab", name="存档").click()
    assert toggle.get_attribute("aria-checked") == "false"
    assert interval.is_disabled() and interval.input_value() == "5"
    assert not page.locator(".save-options :is(h3, p)").count()
    toggle.click()
    page.locator('.save-options[aria-busy="false"] [aria-checked="true"]').wait_for()
    assert interval.is_enabled() and interval.input_value() == "5"
    assert page.locator(".save-options b").inner_text() == "5 手"
    assert not page.locator(".save-options :is(h3, p)").count()
    page.wait_for_function(
        "async()=>(await(await fetch('/api/menu')).json()).effects.autosave"
    )
    assert session.store.effects()["save_interval"] == 5
    page.mouse.move(5, 5)
    page.screenshot(path=QA / "save-options.png", animations="disabled")


def check_feedback(page):
    def check(message):
        status = page.get_by_text(message, exact=True)
        status.wait_for()
        assert status.evaluate("""el => {
            const t = el.getBoundingClientRect()
            const d = document.querySelector('article').getBoundingClientRect()
            return t.x >= 0 && t.right <= innerWidth && (t.bottom <= d.top || t.x >= d.right)
        }""")

    page.set_viewport_size(dict(width=390, height=720))
    stack = page.get_by_label("初始筹码")
    stack.fill("1")
    page.get_by_role("button", name="开始游戏").click()
    check("请检查盲注、筹码和升盲间隔")
    stack.fill("20000")
    # Exercise a wrapped model error without sending a profile to any service.
    page.set_viewport_size(dict(width=320, height=520))
    page.get_by_role("button", name="添加模型").click()
    error = "测试失败，请检查地址、模型、密钥或 JSON 响应"
    endpoint = "**/api/profiles?test=true"
    page.route(
        endpoint, lambda route: route.fulfill(status=400, json={"detail": error})
    )
    page.get_by_role("button", name="测试连接").click()
    check(error)
    page.unroute(endpoint)
    page.keyboard.press("Escape")
    page.set_viewport_size(dict(width=1280, height=720))


def run():
    with browser_game(delay=lambda: 6) as (session, browser, url):
        page = browser.new_page(viewport={"width": 1280, "height": 720})
        page.set_default_timeout(6000)
        lookups = []
        errors = []
        page.on(
            "request", lambda r: lookups.append(r.url) if "/seats/" in r.url else None
        )
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url)

        def click(text):
            page.get_by_text(text, exact=True).first.click()

        def entrance():
            return page.get_by_role("dialog").evaluate("""el => {
                const style = getComputedStyle(el)
                const shade = getComputedStyle(el.closest('.shade'))
                return [style.animationName, parseFloat(style.animationDuration),
                        style.animationTimingFunction, shade.backdropFilter]
            }""")

        page.wait_for_selector("nav button:enabled")
        click("加载存档")
        lobby = entrance()
        assert lobby[0] == "reveal" and 0 < lobby[1] < 0.18
        assert lobby[3] == "none"
        page.keyboard.press("Escape")
        page.locator(".shade").wait_for(state="detached")
        click("玩家档案")
        assert entrance() == lobby
        page.keyboard.press("Escape")
        page.locator(".shade").wait_for(state="detached")
        click("游戏设置")
        assert entrance() == lobby
        assert not page.get_by_role("tab", name="游戏", exact=True).count()
        check_panels(page)
        check_autosave(page, session)
        page.keyboard.press("Escape")
        page.locator(".settings").wait_for(state="detached")
        page.route("**/api/settings", lambda r: r.abort(), times=1)
        click("新游戏")
        page.get_by_role("alert").wait_for()
        assert not page.get_by_role("button", name="开始游戏").count()
        click("重试")
        page.locator(".new-game .gold:enabled").wait_for()
        assert "自动保存" not in page.locator(".new-game").inner_text()
        assert session.autosave and session.store.effects()["save_interval"] == 5
        assert page.get_by_label("参与人数").input_value() == "6"
        assert session.game is None
        page.get_by_label("参与人数").select_option("8")
        assert page.get_by_label("电脑 7 风格").input_value() == "random"
        assert not page.get_by_label("统一难度").count()
        page.get_by_label("电脑 7 难度").select_option("hard")
        page.get_by_label("电脑 1 风格").select_option("lag")
        die = page.get_by_role("button", name="全部随机")
        assert die.get_attribute("title") == "全部随机"
        assert not die.inner_text() and die.locator("svg").is_visible()
        die.click()
        for caption in ("电脑 1 难度", "电脑 1 风格"):
            assert page.get_by_label(caption).get_attribute("title") == caption

        def values():
            return page.locator(".cpu select").evaluate_all(
                "els => els.map(el => el.value)"
            )

        rolled = values()
        assert len(rolled) == 14
        assert all(mode in LOCAL_MODES for mode in rolled[::2])
        assert all(style in STYLES for style in rolled[1::2])
        page.get_by_label("电脑 1 难度").select_option("normal")
        page.get_by_label("电脑 2 风格").select_option("nit")
        page.get_by_label("电脑 3 难度").select_option("random")
        page.get_by_label("电脑 3 风格").select_option("random")
        draft = values()
        assert draft[0] == "normal" and draft[3:6] == ["nit", "random", "random"]
        assert draft[1:3] == rolled[1:3] and draft[6:] == rolled[6:]
        check_panels(page, new_game=True)
        page.mouse.move(5, 5)
        page.screenshot(path=QA / "settings-game.png", animations="disabled")
        check_feedback(page)
        assert session.store.settings() is None
        click("开始游戏")
        page.wait_for_selector("article", state="detached")
        settings = session.store.settings()
        assert settings["bots"] == draft[::2] and settings["styles"] == draft[1::2]
        assert session.game.settings["bots"][2] in LOCAL_MODES
        assert session.game.settings["styles"][2] in STYLES
        page.wait_for_selector(".seat")
        assert not lookups
        assert "nit" not in page.locator("body").inner_text().lower()
        page.locator(".info").nth(1).click()
        page.wait_for_selector('.stats-list[aria-busy="false"]')
        assert page.locator(".seat-info").evaluate(
            "el => getComputedStyle(el).animationName === 'none'"
        )
        assert len(lookups) == 1 and "hidden" not in lookups[0]
        assert page.locator(".stats-list dt").count() == 4
        assert not page.locator(".revealed").count()
        click("显示隐藏信息")
        page.wait_for_selector(".revealed")
        assert "Nit" in page.locator(".revealed").inner_text()
        assert "hidden=true" in lookups[-1]
        page.screenshot(path=QA / "seat-info.png", animations="disabled")
        page.get_by_label("关闭详情").click()
        page.locator(".info").nth(1).click()
        page.wait_for_selector('.stats-list[aria-busy="false"]')
        assert not page.locator(".revealed").count()
        page.get_by_label("关闭详情").click()
        page.get_by_role("button", name="游戏设置").click()
        page.get_by_role("tabpanel", name="效果").wait_for()
        assert entrance() == lobby
        assert not page.get_by_role("tab", name="游戏", exact=True).count()
        page.get_by_role("tab", name="存档").click()
        assert page.get_by_label("保存间隔").input_value() == "5"
        page.keyboard.press("Escape")
        page.locator("article.settings").wait_for(state="detached")
        click("行动记录")
        assert entrance() == lobby
        page.keyboard.press("Escape")
        page.emulate_media(reduced_motion="reduce")
        click("行动记录")
        assert entrance()[0] == "none"
        page.keyboard.press("Escape")
        page.emulate_media(reduced_motion="no-preference")
        exit_game(page)
        menu(page)
        click("新游戏")
        page.get_by_label("电脑 7 难度").wait_for()
        assert values() == draft
        click("恢复默认")
        assert page.get_by_label("参与人数").input_value() == "6"
        page.keyboard.press("Escape")
        page.locator("article.settings").wait_for(state="detached")
        assert session.store.settings() == settings
        assert page.get_by_role("button", name="新游戏").evaluate(
            "b=>b===document.activeElement"
        )
        assert not errors, errors
        print("Fixed-size tabs at 8 sizes, random settings and seat inspector passed.")


if __name__ == "__main__":
    run()
