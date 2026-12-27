"""Preferences, the optional second reveal, and remounting the inspector."""

from .edge import browser_game
from .workspace import QA, SIZES

PANEL = """(dialog, fit) => {
    const issues = []
    const tabs = dialog.querySelector('.tabs')
    const contents = dialog.querySelector('.settings-fields,.options')
    const frame = [dialog, tabs].flatMap(el => {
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


def check_panels(page):
    dialog = page.locator("article.settings")
    page.evaluate("document.fonts.ready")
    dialog.evaluate("el => Promise.all(el.getAnimations().map(a => a.finished))")
    for w, h in [*SIZES, (960, 540), (390, 720)]:
        page.set_viewport_size(dict(width=w, height=h))
        frame = None
        for name in ["游戏", "效果", "音效"]:
            page.get_by_role("tab", name=name, exact=True).click()
            page.get_by_role("tabpanel", name=name, exact=True).wait_for()
            result = dialog.evaluate(PANEL, (w, h) in SIZES)
            assert not result["issues"], (w, name, result)
            assert frame is None or frame == result["frame"], (w, name, result)
            frame = result["frame"]
            assert "更改即时生效" not in dialog.inner_text()
    page.set_viewport_size(dict(width=1280, height=720))
    page.get_by_role("tab", name="游戏", exact=True).click()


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
    page.get_by_role("button", name="保存设置").click()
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

        page.wait_for_selector("nav button:enabled")
        click("游戏设置")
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
        assert (
            page.locator(".cpu select").evaluate_all("els => els.map(el => el.value)")
            == ["random"] * 14
        )
        page.get_by_label("电脑 1 难度").select_option("normal")
        page.get_by_label("电脑 2 风格").select_option("nit")
        check_panels(page)
        page.mouse.move(5, 5)
        page.screenshot(path=QA / "settings-game.png", animations="disabled")
        check_feedback(page)
        click("保存设置")
        page.wait_for_selector("article", state="detached")
        settings = session.store.settings()
        assert settings["bots"] == ["normal"] + ["random"] * 6
        assert settings["styles"] == ["random", "nit"] + ["random"] * 5
        click("新游戏")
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
        page.get_by_role("tab", name="游戏", exact=True).click()
        page.get_by_text("比赛设置将在下一场新游戏中生效。").wait_for()
        assert page.get_by_label("电脑 2 风格").input_value() == "nit"
        page.keyboard.press("Escape")
        page.locator("article.settings").wait_for(state="detached")
        assert not errors, errors
        print("Fixed-size tabs at 8 sizes, random settings and seat inspector passed.")


if __name__ == "__main__":
    run()
