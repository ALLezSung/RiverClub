"""Menu continuity, focus, live settings and failure recovery in a clean profile."""

from .edge import browser_game
from .sync_qa import WIRE, hold, release


def run():
    with browser_game() as (session, browser, url):
        page = browser.new_page(viewport={"width": 1366, "height": 768})
        page.set_default_timeout(9000)
        page.add_init_script("(" + WIRE + ")()")
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url)
        page.locator(".night-air").wait_for()
        page.evaluate("""() => {
          window.sky = document.querySelector(".sky canvas")
          window.air = document.querySelector(".night-air")
        }""")

        def button(name):
            return page.get_by_role("button", name=name, exact=True)

        def tab(name):
            page.get_by_role("tab", name=name, exact=True).click()

        def dismiss():
            page.keyboard.press("Escape")
            page.locator(".shade").wait_for(state="detached")

        for name in ["新游戏", "游戏设置", "玩家档案", "加载存档"] * 2:
            button(name).focus()
            page.keyboard.press("Enter")
            dialog = page.get_by_role("dialog", name=name)
            dialog.wait_for()
            assert dialog.evaluate("el=>getComputedStyle(el).animationName") == "reveal"
            assert page.locator(".lobby-frame").evaluate("el=>el.inert")
            page.keyboard.press("Shift+Tab")
            assert dialog.evaluate("el=>el.contains(document.activeElement)")
            page.keyboard.press("Tab")
            page.mouse.move(20, 25)
            page.wait_for_function("sky.style.transform.includes('translate(')")
            first = page.evaluate("sky.style.transform")
            page.mouse.move(1200, 650)
            page.wait_for_function("old=>sky.style.transform!==old", arg=first)
            assert page.evaluate("sky.isConnected && air.isConnected")
            dismiss()
            assert button(name).evaluate("el=>el===document.activeElement")
        page.emulate_media(reduced_motion="reduce")
        page.locator(".night-air").wait_for(state="detached")
        button("玩家档案").click()
        assert page.locator(".vault").evaluate("el=>el.getAnimations().length===0")
        assert not page.evaluate("sky.style.transform")
        dismiss()
        page.emulate_media(reduced_motion="no-preference")
        page.locator(".night-air").wait_for()

        button("游戏设置").click()
        tab("效果")
        shake = page.get_by_role("switch", name="屏幕震动")
        hold(page, "effects", before=True)
        shake.click()
        page.wait_for_function("!!syncQA.resume")
        assert shake.get_attribute("aria-checked") == "false"
        assert session.store.effects().get("shake", True)
        # Pending values must survive a switch to a different tab and a burst.
        tab("音效")
        slider = page.get_by_label("主音量")
        slider.focus()
        for _ in range(8):
            page.keyboard.press("ArrowLeft")
        assert slider.input_value() == "62"
        assert page.get_by_text("62%", exact=True).is_visible()
        release(page)
        page.wait_for_function(
            "async()=> (await (await fetch('/api/menu')).json()).effects.master===62"
        )
        assert session.store.effects()["shake"] is False
        # A failed write rolls back to the last acknowledged setting.
        page.route(
            "**/api/effects?*",
            lambda r: r.fulfill(status=503, json={"detail": "无法写入偏好"}),
            times=1,
        )
        page.keyboard.press("ArrowLeft")
        page.get_by_text("无法写入偏好").wait_for()
        page.wait_for_function("document.querySelector('.volume input').value==='62'")
        # The first edit has committed, but its HTTP acknowledgement is still
        # in transit. A second edit is pending only inside this browser.
        writes = []

        def track(request):
            if "/api/effects?" in request.url:
                writes.append(request.post_data_json["master"])

        page.on("request", track)
        hold(page, "effects")
        slider.press("ArrowLeft")
        page.wait_for_function("!!syncQA.resume")
        slider.press("ArrowLeft")
        assert slider.input_value() == "60" and session.store.effects()["master"] == 61

        # Reuse the isolated database but change process identity on reconnect.
        # Do not let the uncommitted 60 follow the user to the new instance.
        session.instance = "new-server"
        page.evaluate("""() => {
          syncQA.oldResume = syncQA.resume
          syncQA.resume = null
          syncQA.socket.close()
        }""")
        page.locator("article.settings").wait_for(state="detached")
        button("游戏设置").click()
        tab("音效")
        page.wait_for_function("document.querySelector('.volume input').value==='61'")

        # The delayed acknowledgement cannot release the new write's lock.
        hold(page, "effects", before=True)
        slider.press("ArrowRight")
        page.wait_for_function("!!syncQA.resume")
        page.evaluate("syncQA.oldResume()")
        page.wait_for_function("syncQA.finished")
        slider.press("ArrowRight")
        assert slider.input_value() == "63"
        page.evaluate("syncQA.finished=false")
        release(page)
        page.wait_for_function(
            "async()=> (await (await fetch('/api/menu')).json()).effects.master===63"
        )
        page.remove_listener("request", track)
        assert writes == [61, 62, 63], writes

        tab("效果")
        page.get_by_role("switch", name="装饰性特效").click()
        page.locator(".night-air").wait_for(state="detached")
        dismiss()
        button("加载存档").click()
        assert page.locator("article.load").evaluate("el=>!el.getAnimations().length")
        dismiss()
        assert not errors, errors
        print(
            "Continuous menu, keyboard, motion preferences, delayed and failed writes OK"
        )


if __name__ == "__main__":
    run()
