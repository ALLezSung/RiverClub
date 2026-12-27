"""Run after a frontend build with python -m tests.browser_smoke. Uses a temporary DB."""

import os
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

import uvicorn
from playwright.sync_api import sync_playwright


def exercise(page, session):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.set_default_timeout(6000)
    page.goto("http://127.0.0.1:18768")

    def click(label):
        page.get_by_text(label, exact=True).first.click()

    def snap(name):
        if os.getenv("RIVER_QA"):
            page.wait_for_timeout(550)
            page.screenshot(path=str(Path(os.environ["RIVER_QA"]) / (name + ".png")))

    def leave():
        click("回到主菜单")
        click("确认离开")
        page.wait_for_selector("nav button:enabled")

    page.wait_for_selector("nav button:enabled")
    snap("lobby")
    for n in (8, 2, 6):
        click("初始游戏设置")
        page.locator("select").first.select_option(str(n))
        click("保存设置")
        page.wait_for_selector("article", state="detached")
        click("新游戏")
        page.wait_for_selector(".scene canvas")
        assert page.locator(".seat").count() == n
        snap("table" + str(n))
        click("保存游戏")
        page.get_by_text("已保存当前牌局").wait_for()
        leave()
        click("加载存档")
        page.locator(".saves button").first.click()
        page.wait_for_selector(".scene canvas")
        assert page.locator(".seat").count() == n
        leave()
        print("menu, render, save and load:", n)

    # A second client returns to the menu before the first POST is delivered.
    # WS has already applied the newer state when the old HTTP response arrives.
    def delayed(route):
        response = route.fetch()
        assert response.ok
        page.wait_for_selector(".scene canvas")
        result = page.request.post(
            "http://127.0.0.1:18768/api/play",
            data={"op": "menu", "version": response.json()["version"]},
        )
        assert result.ok, result.text()
        page.wait_for_selector("nav")
        route.fulfill(response=response)

    session.delay = lambda: 10
    page.route("**/api/play", delayed, times=1)
    with page.expect_response("**/api/play") as received:
        click("新游戏")
    assert received.value.ok
    page.wait_for_selector("nav button:enabled")
    assert not page.locator(".scene").count()
    print("Stale HTTP response ignored after WS game replacement")
    session.delay = lambda: 0.035
    click("新游戏")
    for step in range(32):
        page.wait_for_timeout(220)
        if page.locator(".result").count():
            click("下一手")
        elif page.locator(".amount").count():
            click("MAX")
            page.locator(".move.gold").click()
            click("取消")
            click("MIN")
            assert page.locator(".move.gold").is_enabled()
            snap("actions")
            break
    else:
        raise AssertionError("could not exercise raise")
    for step in range(60):
        page.wait_for_timeout(240)
        if page.locator(".slots .filled").count() >= 3:
            snap("board")
            break
        if page.locator(".result").count():
            click("下一手")
        elif page.locator(".mint").count():
            page.locator(".mint").click()
        elif page.locator(".all").count():
            page.locator(".all").click()
            click("确认全下")
    assert page.locator(".slots .filled").count() >= 3
    click("行动记录")
    assert page.locator(".history").count() == 1
    assert not errors, errors
    print("All-in confirmation, hand history and community cards passed.")


def run():
    with TemporaryDirectory() as folder:
        os.environ["RIVER_DATA"] = folder
        from backend.poker.web import app, session

        server = uvicorn.Server(uvicorn.Config(app, port=18768, log_level="warning"))
        thread = Thread(target=server.run, daemon=True)
        thread.start()
        try:
            for _ in range(80):
                if server.started:
                    break
                time.sleep(0.1)
            assert server.started
            with sync_playwright() as p:
                browser = p.chromium.launch(
                    channel="msedge",
                    headless=True,
                    args=["--enable-unsafe-swiftshader"],
                )
                try:
                    exercise(
                        browser.new_page(viewport={"width": 1366, "height": 768}),
                        session,
                    )
                finally:
                    browser.close()
        finally:
            server.should_exit = True
            thread.join(5)


if __name__ == "__main__":
    run()
