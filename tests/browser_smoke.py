"""Run after a frontend build with python -m tests.browser_smoke. Uses a temporary DB."""

import os

from scripts.release_files import version

from .edge import browser_game, start_game
from .workspace import QA


def exercise(page, session, url):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.set_default_timeout(6000)
    page.goto(url)

    def click(label):
        page.get_by_role("button", name=label, exact=True).first.click()

    def snap(name):
        if os.getenv("RIVER_QA"):
            page.wait_for_timeout(550)
            page.screenshot(path=QA / (name + ".png"))

    def leave():
        click("回到主菜单")
        click("确认离开")
        page.wait_for_selector("nav button:enabled")

    page.wait_for_selector("nav button:enabled")
    assert page.locator("footer span").inner_text() == f"V {version()}"
    assert page.locator("footer button").inner_text() == "检查更新"
    assert page.request.get(url + "/api/health").json()["version"] == version()
    snap("lobby")
    # Exercise the new-version dialog without contacting GitHub or downloading.
    target = "https://github.com/ALLezSung/RiverClub/releases/tag/v99.0.0"
    page.route(
        "**/api/updates",
        lambda route: route.fulfill(
            json=dict(current=version(), latest="99.0.0", download=target)
        ),
        times=1,
    )
    click("检查更新")
    page.get_by_text("发现新版本", exact=True).wait_for()
    assert page.locator(".updates dd").all_text_contents() == [
        "v" + version(),
        "v99.0.0",
    ]
    assert not page.locator(".updates p").count()
    assert page.locator(".updates a").get_attribute("href") == target
    click("稍后再说")
    page.locator(".updates").wait_for(state="detached")
    for n in (8, 2, 6):
        click("新游戏")
        assert session.game is None
        page.locator("select").first.select_option(str(n))
        click("开始游戏")
        page.wait_for_selector("article", state="detached")
        page.wait_for_selector(".scene canvas")
        assert page.locator(".seat").count() == n
        snap("table" + str(n))
        click("保存游戏")
        page.get_by_text("已保存当前牌局").wait_for()
        leave()

        def delayed_saves(route):
            # A slow list request must not leave the last game's save clickable.
            response = route.fetch()
            page.wait_for_timeout(120)
            assert not page.locator(".saves button").count()
            route.fulfill(response=response)

        page.route("**/api/saves", delayed_saves, times=1)
        click("加载存档")
        first = page.get_by_role("button", name="载入", exact=True).first
        assert f"{n} 人桌" in first.inner_text()
        first.click()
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
            url + "/api/play",
            data={"op": "menu", "version": response.json()["version"]},
        )
        assert result.ok, result.text()
        page.wait_for_selector("nav")
        route.fulfill(response=response)

    session.delay = lambda: 10
    page.route("**/api/play", delayed, times=1)
    with page.expect_response("**/api/play") as received:
        start_game(page)
    assert received.value.ok
    page.wait_for_selector("nav button:enabled")
    assert not page.locator(".scene").count()
    print("Stale HTTP response ignored after WS game replacement")
    session.delay = lambda: 0.035
    start_game(page)
    for step in range(32):
        page.wait_for_timeout(220)
        if page.locator(".result").count():
            click("下一手")
        elif page.locator(".amount").count():
            page.get_by_label("下注滑块").press("End")
            page.locator(".move.gold").click()
            assert page.get_by_role("button", name="确认全下").is_visible()
            click("MIN")
            assert not page.get_by_role("button", name="确认全下").count()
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
    # Keep a legal action open through save/load and guarantee a flop on
    # a check/call line. Full policy games run in endurance_qa.
    def continue_hand(view, _mode, _seed):
        return ("check" if view["legal"]["check"] else "call", 0)

    with browser_game(delay=lambda: 0.12, local_choice=continue_hand) as (
        session,
        browser,
        url,
    ):
        exercise(
            browser.new_page(viewport={"width": 1366, "height": 768}), session, url
        )


if __name__ == "__main__":
    run()
