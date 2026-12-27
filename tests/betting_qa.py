"""Exercise real raises, including controlled range input during pointer drags."""

from playwright.sync_api import expect

from backend.poker.engine import Game
from backend.poker.session import Session

from .edge import browser_game
from .workspace import QA


class BettingSession(Session):
    facing_raise = False

    def command(self, cmd):
        if cmd["op"] != "new" or cmd["version"] != self.version:
            return super().command(cmd)
        game = Game(cmd["settings"], 3 if self.facing_raise else 1)
        if self.facing_raise:
            game.act("raise", 421)
        assert game.actor == 0
        self.replace(game)


def run():
    with browser_game(BettingSession, delay=lambda: 30) as (session, browser, url):
        page = browser.new_page(viewport={"width": 1280, "height": 720}, has_touch=True)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url)
        page.wait_for_selector("nav")
        amount = page.get_by_label("目标总额")
        slider = page.get_by_role("slider", name="下注滑块")
        presets = page.locator(".amount button")
        raise_button = page.locator(".move.gold")
        all_in = page.locator(".move.all")
        dialog = page.get_by_role("alertdialog", name="确定全下？")

        def deal(stack, small=100, facing_raise=False):
            session.facing_raise = facing_raise
            settings = {
                "small": small,
                "stack": stack,
                "bots": ["normal"] * 2,
                "interval": 20,
            }
            res = page.request.post(
                url + "/api/play",
                data={"op": "new", "settings": settings, "version": session.version},
            )
            assert res.ok, res.text()
            if session.game.legal()["minimum"]:
                expect(slider).to_have_attribute("max", str(stack))
            else:
                expect(slider).to_have_count(0)

        def drag(target, offset=0):
            rail = page.locator(".raise-rail").bounding_box()
            start = int(slider.get_attribute("min"))
            end = int(slider.get_attribute("max"))
            width = rail["width"]
            y = rail["y"] + rail["height"] / 2

            def x(value):
                return rail["x"] + width * (value - start) / (end - start)

            page.mouse.move(x(int(slider.input_value())), y)
            page.mouse.down()
            page.mouse.move(x(target) + offset, y, steps=8)
            value = slider.input_value()
            page.mouse.up()
            assert slider.input_value() == amount.input_value() == value
            assert page.locator(".raise-rail").bounding_box()["x"] == rail["x"]
            return int(value)

        deal(20_000)
        expect(presets).to_have_text(["MIN", "½ POT", "¾ POT", "POT"])
        for i, expected in enumerate([400, 450, 575, 700]):
            presets.nth(i).click()
            assert int(amount.input_value()) == expected
        # In high contrast the rail has an extra border. A tap near the
        # ninth mark must still select the absolute 45 BB total.
        page.emulate_media(forced_colors="active")
        tick = page.locator(".raise-rail i").nth(8).bounding_box()
        page.touchscreen.tap(tick["x"] + 3, tick["y"] + tick["height"] / 2)
        expect(slider).to_have_value("9000")
        expect(amount).to_have_value("9000")
        page.emulate_media(forced_colors="none")
        presets.first.click()
        assert drag(9000, 3) == 9000
        assert 9300 < drag(9500) < 9700
        assert drag(9000, -3) == 9000
        page.locator(".bar").screenshot(path=QA / "betting.png")
        assert drag(20_000, -3) < 20_000
        assert drag(20_000, 2) == 20_000
        assert drag(400, -2) == 400
        for key, expected in [
            ("ArrowRight", 1000),
            ("Shift+ArrowRight", 1001),
            ("ArrowLeft", 1000),
            ("Home", 400),
            ("End", 20_000),
        ]:
            slider.press(key)
            assert int(amount.input_value()) == expected
        for button in [raise_button, all_in]:
            button.click()
            expect(dialog).to_be_visible()
            page.keyboard.press("Escape")
            expect(dialog).to_be_hidden()
            assert session.game.actor == 0
        for invalid in ("", "399", "20001", "579.5"):
            amount.fill(invalid)
            assert raise_button.is_disabled()

        # Manual input must bypass magnetic rounding, including on submission.
        amount.fill("9001")
        assert slider.input_value() == "9001"

        def inspect_busy(route):
            expect(page.locator(".bar :is(button,input):enabled")).to_have_count(0)
            route.continue_()

        page.route("**/api/play", inspect_busy, times=1)
        with page.expect_response("**/api/play") as action:
            raise_button.click()
        assert action.value.ok
        assert session.game.events[-1] == [0, 0, "Raise", 9001]

        deal(19_753, facing_raise=True)
        assert int(amount.input_value()) == 642
        assert drag(10_000, 2) == 10_000  # Absolute BB, not relative to 642.
        assert drag(19_753, 2) == 19_753
        assert drag(642, -2) == 642
        page.set_viewport_size({"width": 800, "height": 650})
        expect(page.locator(".raise-rail i")).to_have_count(9)
        slider.press("ArrowUp")
        assert amount.input_value() == "2000"
        page.set_viewport_size({"width": 1280, "height": 720})
        deal(3700)
        assert drag(1600, -2) == 1600  # One BB between marks.
        deal(450)
        assert drag(425) == 425
        slider.press("ArrowDown")
        assert amount.input_value() == "424"
        presets.last.click()
        assert amount.input_value() == "450"
        deal(100_000_000, small=1)
        assert drag(60_000_000, 2) == 60_000_000
        assert page.locator(".raise-rail i").count() < 30
        deal(400)
        assert slider.is_disabled()
        raise_button.click()
        dialog.get_by_text("取消").click()
        deal(350)
        assert raise_button.count() == 0
        all_in.click()
        with page.expect_response("**/api/play") as action:
            dialog.get_by_text("确认全下").click()
        assert action.value.ok
        assert session.game.events[-1] == [0, 0, "All in", 350]
        assert not errors, errors
        print("Betting presets, touch, snapping, exact input, busy and all-in passed")


if __name__ == "__main__":
    run()
