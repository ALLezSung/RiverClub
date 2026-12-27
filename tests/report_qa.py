"""Check the packaged HTML offline against the current JSON evidence."""

import json

from playwright.sync_api import sync_playwright

from scripts.release_files import version
from scripts.release_report import CHECKS, REPORT, SCENES

from .workspace import QA, ROOT

DOCS = ROOT / "docs"


def verify(page):
    page.goto(REPORT.as_uri())
    page.wait_for_function(
        "Array.from(document.images).every(img=>img.complete && img.naturalWidth)"
    )
    assert page.title().startswith(f"River Club v{version()} ·")
    assert page.locator("h1 small").inner_text().endswith("v" + version())
    assert page.locator(".plate img").count() == 1
    assert page.locator("#validation figure img").evaluate("e=>e.naturalWidth===1280")
    buttons = page.locator(".tabs button")
    assert buttons.all_inner_texts() == [label for _, label, _ in SCENES]
    assert page.locator(".plate img").get_attribute("alt") == "河牌行动"
    arena = json.loads(
        (ROOT / "training/reports/arena.json").read_text(encoding="utf8")
    )
    expected = sum(
        p["rank"]["low"] <= 0 <= p["rank"]["high"] for p in arena["paired"].values()
    )
    assert page.locator(".pair:not(.ticks)").count() == len(arena["paired"])
    assert page.locator(".pair.unclear").count() == expected

    def measurement(name):
        return json.loads(
            (DOCS / "measurements/experience" / (name + ".json")).read_text(
                encoding="utf8"
            )
        )

    perf = measurement("edge-runs")
    checks = json.loads(CHECKS.read_text(encoding="utf8"))
    assert checks["version"] == version()
    assert page.locator("#release-1").is_visible()
    last = measurement("endurance")["observations"][-1]
    assert page.locator(".metrics strong").all_text_contents() == [
        str(checks["pytest"]["v2"]),
        f"{arena['games']:,}",
        f"{perf['runs'][perf['representative']]['complex']['fps']:.2f} FPS",
        str(last["hands"]),
    ]
    for w, h in ((1366, 768), (390, 844), (1280, 720), (1920, 1080)):
        page.set_viewport_size({"width": w, "height": h})
        page.evaluate("window.scrollTo(0, 0)")
        page.wait_for_timeout(135)
        assert page.evaluate(
            "document.documentElement.scrollWidth === window.innerWidth"
        ), w
        assert page.locator(".links").evaluate("el=>el.scrollWidth<=el.clientWidth"), w
        if w in (1366, 390):
            page.screenshot(path=QA / f"report-{w}.png")
        for section in ("conclusion", "audit"):
            page.locator(f'.links a[href="#{section}"]').click()
            page.wait_for_selector(f'.links .on[href="#{section}"]')
            assert page.evaluate(
                """id=>document.getElementById(id).getBoundingClientRect().top >=
                    document.querySelector("header").getBoundingClientRect().bottom""",
                section,
            ), (section, w)
    for k in range(buttons.count()):
        buttons.nth(k).click()
        assert page.locator(".tabs button[aria-pressed='true']").count() == 1
        assert page.locator("#slides figure:visible").count() == 1
        assert page.locator("#slides figure").nth(k).is_visible()
    page.keyboard.press("ArrowRight")
    assert page.locator("#slides figure").first.is_visible()
    assert page.evaluate(
        "Array.from(document.links).every(a=>a.hash && document.getElementById(a.hash.slice(1)))"
    )
    assert page.evaluate(
        "Array.from(document.querySelectorAll('table')).every(t=>Array.from(t.rows).every(r=>r.cells.length===t.rows[0].cells.length))"
    )


def run():
    errors = []
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        try:
            page = browser.new_page(
                viewport={"width": 1366, "height": 768}, offline=True
            )
            page.set_default_timeout(7000)
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.on(
                "request",
                lambda r: (
                    errors.append(r.url[:70])
                    if not r.url.startswith(("file:", "data:"))
                    else None
                ),
            )
            verify(page)
            assert not errors, errors
        finally:
            browser.close()
    print(
        "Offline review verified at four sizes: counters, gallery, intervals, tables and navigation."
    )


if __name__ == "__main__":
    run()
