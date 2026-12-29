"""Exercise connection recovery and out-of-date settings with real browser pages.

Run python -m tests.recovery_qa on a built client. The database is disposable.
"""

from backend.poker.engine import Game

from .edge import browser_game, start_game
from .sync_qa import click, exit_game, menu


def run():
    with browser_game(delay=lambda: 30) as (session, browser, url):
        a, b = [
            browser.new_page(viewport=dict(width=1280, height=720)) for _ in range(2)
        ]
        errors = []
        for page in (a, b):
            page.set_default_timeout(4800)
            page.on("pageerror", lambda error: errors.append(str(error)))
        # A functioning live subscription is sufficient to accept the first
        # input even when the independent menu request failed in transit.
        a.route("**/api/menu", lambda route: route.abort())
        a.goto(url)
        b.goto(url)
        menu(b)
        a.wait_for_function("!document.querySelector('nav .gold').disabled")
        start_game(a)
        for page in (a, b):
            page.locator(".scene canvas").wait_for()
        # A fresh window must not offer to replace an unseen live table.
        late = browser.new_page()
        late.set_default_timeout(4800)
        sockets = []
        late.route_web_socket("**/api/live", sockets.append)
        late.goto(url)
        load = late.get_by_role("button", name="加载存档")
        load.wait_for()
        assert load.is_disabled() and late.locator("nav .gold").is_disabled()
        late.get_by_role("button", name="游戏设置").click()
        late.locator("article.settings").wait_for()
        sockets.pop().connect_to_server()
        late.locator(".scene canvas").wait_for()
        assert not late.locator("article").count()
        late.close()
        # Looking at effects during play doesn't fetch model metadata.
        settings = []
        a.on(
            "request",
            lambda r: (
                settings.append(r.url) if r.url.endswith("/api/settings") else None
            ),
        )
        a.get_by_label("游戏设置").click()
        a.get_by_label("扑克牌配色").wait_for()
        assert not settings
        assert not a.get_by_role("tab", name="游戏", exact=True).count()
        a.get_by_role("tab", name="存档").click()
        a.get_by_role("switch", name="自动保存").wait_for()
        assert not settings
        a.get_by_role("button", name="关闭", exact=True).click()
        exit_game(b)
        menu(a, b)
        for page in (a, b):
            click(page, "新游戏")
            page.locator(".fields").wait_for()
        assert len(settings) == 1
        a.get_by_label("电脑 1 风格").select_option("lag")
        b.locator(".fields select").first.select_option("8")
        # A v0.2.2 window can still commit settings independently of a game.
        previous = b.request.get(url + "/api/settings").json()
        config = dict(previous["settings"], bots=["normal"] * 7, styles=["nit"] * 7)
        assert b.request.post(
            url + "/api/settings",
            params={"expected": previous["settings_version"]},
            data=config,
        ).ok
        b.keyboard.press("Escape")
        b.locator("article.settings").wait_for(state="detached")
        click(a, "开始游戏")
        a.locator(".toast:has-text('另一窗口')").wait_for()
        assert a.locator("article.settings").is_visible()
        assert session.game is None and session.store.settings() == config
        assert a.get_by_label("电脑 1 风格").input_value() == "lag"
        a.keyboard.press("Escape")
        click(a, "新游戏")
        assert a.locator(".fields select").first.input_value() == "8"
        # A failed profile connectivity check must not overwrite a draft.
        click(a, "添加模型")
        a.get_by_text("兼容 OpenAI 协议", exact=True).wait_for()
        assert "仅填写受信任的地址" not in a.locator(".model").inner_text()
        assert "仅发送当前席位" not in a.locator(".model").inner_text()
        a.locator(".model input").nth(0).fill("Independent profile")
        a.locator(".model input").nth(1).fill("http://127.0.0.1:1/v1")
        a.locator(".model input").nth(2).fill("test-model")
        a.locator(".model input").nth(3).fill("fixture-only")
        click(a, "测试连接")
        a.locator(".toast:has-text('测试失败')").wait_for()
        assert not session.store.profiles()
        click(a, "保存模型")
        a.locator(".settings .fields").wait_for()
        assert len(session.store.profiles()) == 1
        assert a.get_by_label("电脑 1 难度").input_value() == "normal"
        assert "Independent profile" in a.get_by_label("电脑 1 难度").inner_text()
        click(a, "添加模型")
        assert a.locator(".model input").nth(3).input_value() == ""
        a.keyboard.press("Escape")
        a.locator(".settings .fields").wait_for()
        a.get_by_label("电脑 1 难度").select_option("ai")
        a.get_by_label("配置名称").fill("Second profile")
        a.get_by_label("Base URL").fill("http://127.0.0.1:1/v1")
        a.get_by_label("Model ID").fill("offline-2")
        click(a, "保存模型")
        a.locator(".settings .fields").wait_for()
        profiles = session.store.profiles()
        assert len(profiles) == 2
        first, second = ["ai:" + profile["id"] for profile in profiles]
        assert a.get_by_label("电脑 1 难度").input_value() == second
        a.get_by_label("电脑 2 难度").select_option(first)
        assert a.get_by_label("电脑 1 难度").input_value() == second
        assert a.get_by_label("电脑 2 难度").input_value() == first
        click(a, "全部随机")
        assert all(
            v in ("easy", "normal", "hard")
            for v in a.locator(".cpu select:first-of-type").evaluate_all(
                "els=>els.map(e=>e.value)"
            )
        )
        a.keyboard.press("Escape")
        a.locator("article.settings").wait_for(state="detached")
        assert session.store.settings() == config and session.game is None
        check_inspector(a, session, url)
        assert not errors, errors
        print(
            "Live-only bootstrap, isolated preferences, concurrent settings and model dialog passed."
        )


def check_inspector(page, session, url):
    config = dict(
        small=37,
        stack=20000,
        interval=20,
        bots=["normal", "normal"],
        styles=["nit", "lag"],
    )
    session.store.settings({**config, "bots": ["ai:missing", "normal"]})
    click(page, "新游戏")
    assert page.get_by_label("小盲 / 大盲").input_value() == "37"
    bot = page.get_by_label("电脑 1 难度")
    invalid = bot.locator("option:checked")
    assert invalid.inner_text() == "AI · 模型已失效" and invalid.is_disabled()
    bot.select_option("normal")
    assert bot.input_value() == "normal"
    page.keyboard.press("Escape")
    game = next(g for g in (Game(config, n) for n in range(20)) if g.actor == 0)
    session.store.save(game, False)
    click(page, "加载存档")
    click(page, "载入")
    page.locator(".moves").wait_for()
    all_in = page.locator(".all")
    all_in.click()
    assert all_in.evaluate("el => el === document.activeElement")
    assert all_in.get_attribute("aria-label") == "确认全下"
    assert not page.get_by_role("alertdialog").count()
    page.keyboard.press("Shift+Tab")
    assert not page.get_by_role("button", name="确认全下").count()
    assert page.evaluate("!!document.activeElement.closest('.bar')")
    all_in.click()
    page.keyboard.press("Escape")
    assert all_in.inner_text().startswith("All in")
    assert not session.game.done and session.game.actor == 0

    # The other window acts while our outgoing seat query is still queued.
    status = []

    def delay(route):
        assert "revision=" in route.request.url
        ack = page.request.post(
            url + "/api/play",
            data=dict(op="act", action="call", version=session.version),
        )
        assert ack.ok
        stale = route.fetch()
        status.append(stale.status)
        route.fulfill(response=stale)

    page.route("**/api/seats/1?*", delay, times=1)
    page.locator(".info").first.click()
    page.wait_for_selector('.stats-list[aria-busy="false"]')
    assert status == [409]
    assert "无法读取" not in page.locator(".seat-info").inner_text()
    click(page, "显示隐藏信息")
    page.locator(".revealed").wait_for()
    for key in ["Tab", "Shift+Tab", "Shift+Tab", "Tab"]:
        page.keyboard.press(key)
        assert page.evaluate("!!document.activeElement.closest('.seat-info')")
    page.keyboard.press("Escape")
    page.locator(".info").nth(1).click()
    page.wait_for_selector('.stats-list[aria-busy="false"]')
    assert not page.locator(".revealed").count()
    click(page, "显示隐藏信息")
    page.locator(".revealed:has-text('LAG')").wait_for()
    page.keyboard.press("Escape")
    print("Non-preset blind, inline all-in, stale seat reply and modal focus passed.")


if __name__ == "__main__":
    run()
