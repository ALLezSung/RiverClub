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


def filled(slider):
    """The entire painted track has to sit inside the thumb's travel."""
    return slider.evaluate("""el => {
        const rail = el.parentElement.querySelector('.slider-rail')
        const track = rail.getBoundingClientRect()
        const fill = rail.firstElementChild.getBoundingClientRect()
        const input = el.getBoundingClientRect()
        const style = getComputedStyle(el)
        const inset = parseFloat(style.getPropertyValue('--thumb')) / 2
        if (style.padding !== '0px' || style.borderWidth !== '0px'
            || Math.abs(track.left - input.left - inset) > .05
            || Math.abs(input.right - track.right - inset) > .05
            || !track.width || !fill.height || fill.left !== track.left)
            throw Error('Misaligned slider')
        return fill.width / track.width
    }""")


def check_preferences(page):
    page.get_by_role("button", name="游戏设置").click()
    for tab, names, minimum in [
        ("音效", ["主音量", "背景音乐", "游戏音效", "UI 音效"], "0"),
        ("存档", ["保存间隔"], "1"),
    ]:
        page.get_by_role("tab", name=tab).click()
        for name in names:
            slider = page.get_by_role("slider", name=name)
            for key, expected, fraction in [("End", "100", 1), ("Home", minimum, 0)]:
                slider.press(key)
                expect(slider).to_have_value(expected)
                assert filled(slider) == fraction
    page.keyboard.press("Escape")
    page.locator("article").wait_for(state="detached")


def check_pointer_switch(page, track, slider, amount):
    rail = track.bounding_box()
    x, width = rail["x"], rail["width"]
    y = rail["y"] + rail["height"] / 2
    # A hand-typed amount may be one chip from a magnet. Pressing the
    # thumb without moving it must leave both amount and position intact.
    for raw in ("401", "9001", "10200"):
        amount.fill(raw)
        at = filled(slider)
        page.mouse.move(x + at * width, y)
        page.mouse.down()
        assert filled(slider) == at
        page.mouse.up()
        assert slider.input_value() == amount.input_value() == raw
        assert filled(slider) == at

    # 10,200 is the linear midpoint. Clicking the middle of the rail should
    # still fire an input event and select the new curve's midpoint.
    page.mouse.click(x + width / 2, y)
    midpoint = int(slider.input_value())
    assert 3900 < midpoint < 4100
    slider.press("PageUp")
    assert int(slider.input_value()) > midpoint
    slider.press("PageDown")
    assert int(slider.input_value()) == midpoint

    cdp = page.context.new_cdp_session(page)
    for event, at in [("touchStart", 0.5), ("touchMove", 1 / 3)]:
        cdp.send(
            "Input.dispatchTouchEvent",
            dict(type=event, touchPoints=[dict(x=x + at * width, y=y)]),
        )
    expect(amount).to_have_value("2000")
    at = filled(slider)
    cdp.send("Input.dispatchTouchEvent", dict(type="touchCancel", touchPoints=[]))
    cdp.detach()
    expect(slider).to_have_value("2000")
    assert filled(slider) == at
    slider.press("Shift+ArrowLeft")
    assert slider.input_value() == amount.input_value() == "1999"


def run():
    with browser_game(BettingSession, delay=lambda: 30) as (session, browser, url):
        page = browser.new_page(viewport={"width": 1280, "height": 720}, has_touch=True)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url)
        page.wait_for_selector("nav .gold:enabled")
        check_preferences(page)
        amount = page.get_by_label("目标总额")
        slider = page.get_by_role("slider", name="下注滑块")
        presets = page.locator(".amount button")
        raise_button = page.locator(".move.gold")
        all_in = page.locator(".move.all")
        confirm = page.get_by_role("button", name="确认全下", exact=True)
        track = page.locator(".raise-adjust .slider-rail")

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

        def mark(value):
            tick = track.locator(f'i[data-value="{value}"]').bounding_box()
            rail = track.bounding_box()
            return (tick["x"] + tick["width"] / 2 - rail["x"]) / rail["width"]

        def drag(fraction, offset=0):
            rail = track.bounding_box()
            width = rail["width"]
            y = rail["y"] + rail["height"] / 2
            page.mouse.move(rail["x"] + width * filled(slider), y)
            page.mouse.down()
            page.mouse.move(rail["x"] + width * fraction + offset, y, steps=8)
            value = amount.input_value()
            page.mouse.up()
            assert slider.input_value() == amount.input_value() == value
            assert slider.get_attribute("aria-valuenow") == value
            assert slider.get_attribute("aria-valuetext") == f"{int(value):,} 筹码"
            assert track.bounding_box()["x"] == rail["x"]
            return int(value)

        deal(20_000)
        expect(presets).to_have_text(["MIN", "½ POT", "¾ POT", "POT"])
        for i, expected in enumerate([400, 450, 575, 700]):
            presets.nth(i).click()
            assert int(amount.input_value()) == expected
        # POT projects the native thumb to a fractional offset. A gradient
        # on that first move stalled the next frame on Edge. Check the paint
        # and alignment directly, independent of the runner's refresh rate.
        assert slider.evaluate("""el => {
            const style = getComputedStyle(el)
            const shift = new DOMMatrix(style.getPropertyValue('--thumb-shift')).m41
            const rail = el.parentElement.querySelector('.slider-rail')
            const ratio = (el.valueAsNumber - el.min) / (el.max - el.min)
            const x = rail.getBoundingClientRect().width * ratio + shift
            return shift > 0 && CSS.supports('color', style.getPropertyValue('--grip'))
                && Math.abs(x - rail.firstElementChild.getBoundingClientRect().width) < .05
        }""")
        check_pointer_switch(page, track, slider, amount)
        # The 100 BB stack has a 45 BB tick on its large-bet segment.
        # The high contrast outline must not change hit testing.
        page.emulate_media(forced_colors="active")
        tick = track.locator('i[data-value="9000"]').bounding_box()
        page.touchscreen.tap(tick["x"] + 3, tick["y"] + tick["height"] / 2)
        expect(slider).to_have_value("9000")
        expect(slider).to_have_attribute("aria-valuenow", "9000")
        expect(amount).to_have_value("9000")
        page.emulate_media(forced_colors="none")
        presets.first.click()
        assert drag(mark(9000), 3) == 9000
        assert 9300 < drag((mark(9000) + mark(10_000)) / 2) < 9700
        assert drag(mark(9000), -3) == 9000
        assert drag(1, -3) < 20_000
        assert drag(1, 2) == 20_000 and filled(slider) == 1
        assert drag(0, -2) == 400 and filled(slider) == 0
        for key, expected in [
            ("ArrowRight", 600),
            ("Shift+ArrowRight", 601),
            ("ArrowLeft", 600),
            ("Home", 400),
            ("End", 20_000),
        ]:
            slider.press(key)
            assert int(amount.input_value()) == expected
        actions = []

        def record_action(request):
            if (
                request.url.endswith("/api/play")
                and request.post_data_json["op"] == "act"
            ):
                actions.append(request.post_data_json["action"])

        page.on("request", record_action)
        for button in [raise_button, all_in]:
            original = button.element_handle()
            box = button.bounding_box()
            button.click()
            expect(confirm).to_be_focused()
            assert confirm.evaluate("(el, original) => el === original", original)
            assert confirm.bounding_box() == box
            assert "20,000" in confirm.inner_text()
            assert not page.locator(".shade").count()
            page.keyboard.press("Escape")
            expect(confirm).to_have_count(0)
            assert session.game.actor == 0 and not actions
        # Switching buttons must not confirm the previous action. Nor may a
        # held key, a background tab or changing the amount commit chips.
        all_in.tap()
        expect(all_in).to_have_accessible_name("确认全下")
        page.screenshot(path=QA / "confirm-all-in.png", animations="disabled")
        raise_button.tap()
        expect(raise_button).to_have_accessible_name("确认全下")
        expect(confirm).to_have_count(1)
        amount.fill("9001")
        expect(confirm).to_have_count(0)
        all_in.focus()
        page.keyboard.down("Enter")
        page.keyboard.down("Enter")
        page.keyboard.up("Enter")
        expect(confirm).to_be_focused()
        page.evaluate("window.dispatchEvent(new Event('blur'))")
        expect(confirm).to_have_count(0)
        all_in.click()
        page.keyboard.down("Space")
        page.keyboard.press("Escape")
        page.keyboard.up("Space")
        expect(confirm).to_have_count(0)
        # A pointer pressed before confirmation appeared cannot finish it.
        all_in.focus()
        all_in.hover()
        page.mouse.down()
        page.keyboard.press("Enter")
        page.mouse.up()
        expect(confirm).to_be_focused()
        page.mouse.down()
        page.keyboard.press("Escape")
        page.mouse.up()
        expect(confirm).to_have_count(0)
        # Changing the target while the mouse is down must not turn a
        # cancelled all-in into a regular raise on release.
        slider.press("End")
        raise_button.click()
        page.mouse.down()
        page.keyboard.press("Shift+Tab")
        page.keyboard.press("ArrowDown")
        page.mouse.up()
        expect(amount).to_have_value("19999")
        expect(confirm).to_have_count(0)
        all_in.click()
        page.locator(".log").click()
        expect(confirm).to_have_count(0)
        page.keyboard.press("Escape")
        assert not actions
        for invalid in ("", "399", "20001", "579.5"):
            amount.fill(invalid)
            assert raise_button.is_disabled()

        # Manual input must bypass magnetic rounding, including on submission.
        amount.fill("9001")
        assert slider.input_value() == "9001"
        assert slider.get_attribute("aria-valuenow") == "9001"
        assert slider.get_attribute("aria-valuetext") == "9,001 筹码"
        assert mark(8000) < filled(slider) < mark(10_000)

        def inspect_busy(route):
            expect(page.locator(".bar :is(button,input):enabled")).to_have_count(0)
            route.continue_()

        page.route("**/api/play", inspect_busy, times=1)
        with page.expect_response("**/api/play") as action:
            raise_button.click()
        assert action.value.ok
        assert session.game.events[-1] == [0, 0, "Raise", 9001]
        assert actions == ["raise"]

        deal(19_753, facing_raise=True)
        assert int(amount.input_value()) == 642
        assert drag(mark(10_000), 2) == 10_000  # Absolute BB, not relative to 642.
        assert drag(1, 2) == 19_753
        assert drag(0, -2) == 642
        page.set_viewport_size({"width": 800, "height": 650})
        expect(track.locator("i")).to_have_count(13)
        slider.press("ArrowUp")
        assert amount.input_value() == "1200"
        page.set_viewport_size({"width": 1280, "height": 720})
        deal(3700)
        assert drag(mark(1600), -2) == 1600  # One BB between marks.
        assert abs(filled(slider) - 1200 / 3300) < 0.001
        deal(450)
        assert drag(0.5) == 425
        slider.press("ArrowDown")
        assert amount.input_value() == "424"
        presets.last.click()
        assert amount.input_value() == "450"
        # At 1,000 BB, 2–10 BB formerly occupied 2.5 px on this rail.
        # Test both ends of the amount range and the intervening magnets.
        deal(200_000)
        assert 0.33 < mark(2000) < 0.34
        assert 0.70 < mark(100_000) < 0.77
        assert 470 < drag(1 / 48) < 530
        for value in range(600, 2001, 200):
            assert drag(mark(value), 3) == value
        assert drag(mark(12_000), -3) == 12_000
        page.locator(".bar").screenshot(path=QA / "betting.png")
        assert drag(mark(100_000), 2) == 100_000
        assert drag(mark(110_000), -2) == 110_000
        assert drag(mark(190_000), 2) == 190_000
        assert drag(1, -3) < 200_000
        deal(100_000_000, small=1)
        assert drag(mark(6), -2) == 6
        assert drag(mark(60_000_000), 2) == 60_000_000
        assert track.locator("i").count() < 30
        deal(400)
        assert slider.is_disabled()
        raise_button.click()
        expect(raise_button).to_have_accessible_name("确认全下")
        assert actions == ["raise"]
        # WebKit's default mouse-down blurs a focused button even if it is
        # the target. Reproduce the ordering in the normal Edge suite.
        raise_button.evaluate("""button => {
            document.addEventListener('mousedown', e => {
                if (!e.defaultPrevented && button.contains(e.target)) button.blur()
            }, {once: true})
        }""")
        with page.expect_response("**/api/play") as action:
            raise_button.click()
        assert action.value.ok
        assert session.game.events[-1] == [0, 0, "All in", 400]
        deal(350)
        assert raise_button.count() == 0
        all_in.tap()
        expect(all_in).to_have_accessible_name("确认全下")
        assert actions == ["raise", "allin"]
        page.route("**/api/play", inspect_busy, times=1)
        with page.expect_response("**/api/play") as action:
            all_in.tap()
        assert action.value.ok
        assert session.game.events[-1] == [0, 0, "All in", 350]
        assert actions == ["raise", "allin", "allin"]
        assert not errors, errors
        print("Betting presets, touch, snapping, exact input, busy and all-in passed")


if __name__ == "__main__":
    run()
