"""Measure production DOM updates, frame opportunities and local writes in Edge."""

import json
import math
import os
from statistics import median

from backend.poker.engine import Game
from backend.poker.engine.settings import initial_settings

from .edge import browser_game
from .workspace import QA

MONITOR = """() => {
  const now = () => performance.now()
  window.results = []
  const fetch = window.fetch
  window.fetch = async (...args) => {
    const row = results.at(-1)
    const response = await fetch(...args)
    if (row && String(args[0]).includes('/effects?') && response.ok && row.ack === undefined)
      row.ack = now() - row.start
    return response
  }
  window.onProbe = (key, event) => {
    document.addEventListener(event, (e) => {
      const start = e.timeStamp, el = e.target.closest("button,input,select")
      const row = {key, start, queue: now()-start}
      results.push(row)
      const observer = new MutationObserver(() => {
        observer.disconnect()
        row.dom = now() - start
      })
      if (event === "click" || event === "input")
        observer.observe(el.closest(".shade,.vault"),{attributes:true,subtree:true,childList:true,characterData:true})
      requestAnimationFrame(() => {
        // Two rAF callbacks bracket a rendering opportunity, not a physical display measurement.
        observer.disconnect()
        const anims = el.getAnimations()
        requestAnimationFrame(() => {
          row.frame = now() - start
          Promise.allSettled(anims.map(a=>a.finished)).then(()=>row.settled=now()-start)
        })
      })
    }, {once:true,capture:true})
  }
}"""


def summary(rows):
    def times(values):
        return [
            round(median(values), 2),
            round(sorted(values)[math.ceil(len(values) * 0.95) - 1], 2),
        ]

    return {
        key: {
            field: times(vals)
            for field in ("queue", "dom", "frame", "settled", "ack")
            if (vals := [r[field] for r in rows if r["key"] == key and field in r])
        }
        for key in sorted({r["key"] for r in rows})
    }


def run():
    n = int(os.getenv("RC_SAMPLES", 24))
    variant = os.getenv("RC_PROBE", "current")
    assert variant.replace("-", "").isalnum() and n > 1
    with browser_game() as (session, browser, url):
        for i in range(16):
            session.store.save(
                Game(dict(initial_settings(), styles=["balanced"] * 5), i), False
            )
        page = browser.new_page(viewport={"width": 1920, "height": 1080})
        page.set_default_timeout(8000)
        page.goto(url)
        page.locator("nav button:enabled").first.wait_for()
        page.evaluate("document.fonts.ready")
        page.evaluate(MONITOR)
        if os.getenv("RC_CSS"):
            page.add_style_tag(content=os.environ["RC_CSS"])

        def button(name):
            return page.get_by_role("button", name=name, exact=True)

        def open_dialog(name):
            button(name).click()
            page.wait_for_timeout(450)
            page.screenshot(path=QA / f"{variant}-{name}.png")

        def close():
            page.keyboard.press("Escape")
            page.wait_for_timeout(270)

        def sample(key, el, event="click", value=None):
            rect = el.bounding_box()
            x = rect["x"] + rect["width"] * (value or 0.5)
            y = rect["y"] + rect["height"] / 2
            page.mouse.move(x, y)
            page.evaluate("args=>onProbe(...args)", [key, event])
            page.mouse.click(x, y)
            page.wait_for_function("results.at(-1)?.settled !== undefined")

        def tabs(key):
            buttons = page.locator(".tabs button")
            for i in range(n):
                sample(key, buttons.nth((i + 1) % 2))
                assert buttons.nth((i + 1) % 2).get_attribute("aria-selected") == "true"

        open_dialog("游戏设置")
        page.get_by_label("扑克牌配色").wait_for()
        tabs("settings")
        page.get_by_role("tab", name="效果").click()
        for i in range(n):
            sample("toggle", page.get_by_role("switch", name="屏幕震动"))
            page.wait_for_function("results.at(-1)?.ack !== undefined")
        speed = page.get_by_label("动画速度")
        for i in range(n):
            page.evaluate("onProbe('select','change')")
            speed.select_option("2" if i % 2 == 0 else "1")
            page.wait_for_function("results.at(-1)?.settled && results.at(-1)?.ack")
        page.get_by_role("tab", name="音效").click()
        for i in range(n):
            sample(
                "slider", page.get_by_label("主音量"), "input", 0.25 if i % 2 else 0.72
            )
            page.wait_for_function("results.at(-1)?.ack !== undefined")
        moves = []
        page.on(
            "request",
            lambda req: moves.append(req.url) if "/effects?" in req.url else None,
        )
        rect = page.get_by_label("主音量").bounding_box()
        y = rect["y"] + rect["height"] / 2
        page.mouse.move(rect["x"] + 20, y)
        page.mouse.down()
        page.mouse.move(rect["x"] + rect["width"] - 20, y, steps=60)
        page.mouse.up()
        final = int(page.get_by_label("主音量").input_value())
        assert final > 80  # The last sample is near the right edge of the track.
        page.wait_for_function(
            "async n => (await (await fetch('/api/menu')).json()).effects.master === n",
            arg=final,
        )
        assert session.store.effects()["master"] == final
        writes = len(moves)
        close()
        open_dialog("玩家档案")
        tabs("profile")
        close()
        open_dialog("加载存档")
        for i in range(n):
            el = page.locator(".saves > button, .saves .save-load").nth((i + 1) % 2)
            rect = el.bounding_box()
            page.evaluate("onProbe('list','pointerover')")
            page.mouse.move(
                rect["x"] + rect["width"] / 2, rect["y"] + rect["height"] / 2
            )
            page.wait_for_function("results.at(-1)?.settled !== undefined")
        rows = page.evaluate("results")
        assert all(
            row.get("ack")
            for row in rows
            if row["key"] in ("toggle", "slider", "select")
        )
        assert len(rows) == n * 6
        data = dict(
            browser=browser.version,
            samples=n,
            drag_writes=writes,
            median_p95=summary(rows),
            rows=rows,
        )
        (QA / f"{variant}.json").write_text(json.dumps(data, indent=2), encoding="utf8")
        print(variant, browser.version, writes, data["median_p95"], flush=True)


if __name__ == "__main__":
    run()
