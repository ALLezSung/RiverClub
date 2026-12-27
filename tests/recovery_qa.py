"""Exercise connection recovery and out-of-date settings with real browser pages.

Run python -m tests.recovery_qa on a built client. The database is disposable.
"""

from backend.poker.engine import Game

from .edge import browser_game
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
        click(a, "新游戏")
        for page in (a, b):
            page.locator(".scene canvas").wait_for()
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
        a.get_by_role("tab", name="游戏").click()
        a.locator(".fields").wait_for()
        assert len(settings) == 1
        a.get_by_role("button", name="关闭", exact=True).click()
        exit_game(b)
        menu(a, b)
        for page in (a, b):
            click(page, "游戏设置")
            page.locator(".fields").wait_for()
        a.get_by_label("电脑 1 风格").select_option("lag")
        b.locator(".fields select").first.select_option("8")
        click(b, "保存设置")
        b.locator("article.settings").wait_for(state="detached")
        click(a, "保存设置")
        a.locator(".toast:has-text('另一窗口')").wait_for()
        assert a.locator("article.settings").is_visible()
        assert len(session.store.settings()["bots"]) == 7
        a.keyboard.press("Escape")
        click(a, "游戏设置")
        assert a.locator(".fields select").first.input_value() == "8"
        # A failed profile connectivity check must not overwrite a draft.
        click(a, "添加模型")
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
        a.keyboard.press("Escape")
        a.locator("article.settings").wait_for(state="detached")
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
    session.store.settings(config)
    click(page, "游戏设置")
    assert page.get_by_label("小盲 / 大盲").input_value() == "37"
    page.keyboard.press("Escape")
    game = next(g for g in (Game(config, n) for n in range(20)) if g.actor == 0)
    session.store.save(game, False)
    click(page, "加载存档")
    page.locator(".saves button").first.click()
    page.locator(".moves").wait_for()
    page.locator(".all").click()
    page.keyboard.press("Shift+Tab")
    assert page.evaluate("!!document.activeElement.closest('[role=alertdialog]')")
    page.keyboard.press("Escape")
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
    print(
        "Non-preset blind, all-in confirmation, stale seat reply and modal focus passed."
    )


if __name__ == "__main__":
    run()
