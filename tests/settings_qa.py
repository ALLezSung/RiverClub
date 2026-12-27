"""Preferences, the optional second reveal, and remounting the inspector."""

from .edge import browser_game
from .workspace import QA


def run():
    with browser_game(delay=lambda: 6) as (_, browser, url):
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
        page.locator("article select").first.select_option("8")
        assert page.get_by_label("电脑 7 风格").input_value() == "random"
        click("全部随机")
        page.get_by_label("统一难度").select_option("normal")
        page.get_by_label("电脑 2 风格").select_option("nit")
        page.screenshot(path=QA / "settings-game.png", animations="disabled")
        click("保存设置")
        page.wait_for_selector("article", state="detached")
        click("新游戏")
        page.wait_for_selector(".seat")
        assert not lookups
        assert "nit" not in page.locator("body").inner_text().lower()
        page.locator(".info").nth(1).click()
        page.wait_for_selector(".stats-list")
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
        page.wait_for_selector(".stats-list")
        assert not page.locator(".revealed").count()
        assert not errors, errors
        print("Random settings, 4 public numbers, optional reveal and close passed.")


if __name__ == "__main__":
    run()
