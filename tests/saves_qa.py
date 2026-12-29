"""Exercise independent save slots and late responses in an isolated browser game."""

import json
import sqlite3
from pathlib import Path
from unittest.mock import patch

from backend.poker.engine import Game

from .edge import browser_game, start_game
from .presentation_qa import HeadsUp
from .sync_qa import click, exit_game, menu
from .workspace import QA


def save(page):
    page.locator(".scene canvas").wait_for()
    with page.expect_response("**/api/play") as result:
        click(page, "保存游戏")
    assert result.value.ok, result.value.text()
    page.get_by_text("已保存当前牌局", exact=True).wait_for()


def close(page):
    page.keyboard.press("Escape")
    page.locator("article.load").wait_for(state="detached")
    assert page.get_by_role("button", name="加载存档").evaluate(
        "el=>el===document.activeElement"
    )


def overwrite(page, store):
    click(page, "加载存档")
    page.get_by_text("暂无存档").wait_for()
    close(page)
    start_game(page)
    save(page)
    (original,) = store.saves()
    save(page)
    (latest,) = store.saves()
    assert latest["id"] == original["id"] and latest["stamp"] > original["stamp"]
    exit_game(page)
    menu(page)
    start_game(page)
    save(page)
    fresh, old = store.saves()
    assert fresh["id"] != old["id"] and old == latest
    exit_game(page)
    menu(page)
    return fresh, old


def edit(page, store, fresh, old):
    click(page, "加载存档")
    last = page.locator(".saves li").last
    click(last, "重命名")
    field = page.get_by_role("textbox", name="存档名称")
    assert field.evaluate("el=>el===document.activeElement")
    for invalid in ("   ", "\u200b", "牌" * 41):
        field.fill(invalid)
        assert page.get_by_role("button", name="确认重命名").is_disabled()
    page.keyboard.press("Escape")
    assert last.get_by_role("button", name="重命名").evaluate(
        "el=>el===document.activeElement"
    )
    assert store.saves() == [fresh, old]

    page.keyboard.press("Enter")
    title = '🃏 <em>牌桌</em> "&"'.ljust(40, "牌")
    field.fill("  " + title + "  ")
    page.route(
        "**/saves/*/rename",
        lambda route: route.fulfill(status=503, json={"detail": "暂时无法写入"}),
        times=1,
    )
    field.press("Enter")
    page.get_by_text("暂时无法写入").wait_for()
    assert field.input_value().strip() == title and store.saves() == [fresh, old]
    field.press("Enter")
    last.get_by_text(title, exact=True).wait_for()
    assert old["summary"] in last.inner_text() and not last.locator("em").count()
    click(last, "载入")
    save(page)
    renamed, untouched = store.saves()
    assert renamed["id"] == old["id"] and renamed["custom"]
    assert renamed["title"] == title and renamed["stamp"] > old["stamp"]
    assert untouched == fresh
    exit_game(page)
    menu(page)
    return renamed


def stale_and_delete(page, store, url, renamed):
    click(page, "加载存档")
    first = page.locator(".saves li").first
    click(first, "删除")
    prompt = page.get_by_role("alertdialog")
    assert renamed["title"] in prompt.inner_text()
    # Keyboard defaults to cancelling, never deleting.
    assert prompt.get_by_role("button", name="取消").evaluate(
        "el=>el===document.activeElement"
    )
    page.keyboard.press("Enter")
    prompt.wait_for(state="detached")
    assert store.saves()[0] == renamed

    # A second client renames the selected save after the prompt appears.
    click(first, "删除")
    reply = page.request.post(
        f"{url}/api/saves/{renamed['id']}/rename",
        data={"revision": renamed["revision"], "title": "另一窗口"},
    )
    assert reply.ok
    click(prompt, "确认删除")
    page.locator(".saves [role=alert]").wait_for()
    first.get_by_text("另一窗口").wait_for()
    assert store.saves()[0] == reply.json()
    # A stale load must not open the replacement, either.
    newest = store.slots.rename(renamed["id"], reply.json()["revision"], "保留新名称")
    click(first, "载入")
    first.get_by_text(newest["title"], exact=True).wait_for()
    assert not page.locator(".scene").count()
    click(first, "删除")
    assert newest["title"] in prompt.inner_text()

    # Lose the acknowledgement after SQLite commits. Reconcile by GET, never
    # retry the delete or remove the row now occupying the first position.
    def drop(route):
        assert route.fetch().ok
        route.abort()

    page.route("**/saves/*/delete", drop, times=1)
    keep = store.saves()[1]
    click(prompt, "确认删除")
    page.get_by_text("操作未确认，请核对存档").wait_for()
    first.get_by_text(keep["title"], exact=True).wait_for()
    assert store.saves() == [keep]
    click(first, "删除")
    click(prompt, "确认删除")
    page.get_by_text("暂无存档").wait_for()
    assert not store.saves()
    close(page)


def check_layout(page, row):
    for w, h in [
        (320, 520),
        (390, 720),
        (560, 540),
        (1280, 720),
        (1920, 1080),
        (3840, 2160),
    ]:
        page.set_viewport_size({"width": w, "height": h})
        assert row.evaluate("""row=>{
            row.scrollIntoView({block:'center'})
            return [row,row.closest('.saves'),row.closest('article'),...row.querySelectorAll('button')].every(el=>{
                if(el.scrollWidth>el.clientWidth+1)return false
                if(el.tagName!=='BUTTON')return true
                const r=el.getBoundingClientRect()
                return el.contains(document.elementFromPoint(r.left+r.width/2,r.top+r.height/2))
            })
        }"""), (w, h)
    page.set_viewport_size({"width": 1280, "height": 720})


def legacy_and_layout(page, store):
    raw = json.loads(
        (Path(__file__).parent / "fixtures/v01.json").read_text(encoding="utf8")
    )
    state = json.dumps(raw["end"])
    with store.db() as sql:
        sql.executemany(
            "insert into saves(id,stamp,title,state) values(?,?,?,?)",
            [(str(i), i, f"旧存档 {i}", state) for i in range(200)],
        )
        sql.execute("update saves set stamp=? where id='1'", (-(2**60),))
    click(page, "加载存档")
    last = page.locator(".saves li").last
    last.get_by_text("时间未知").wait_for()
    click(last, "重命名")
    page.get_by_role("textbox").fill("牌" * 40)
    click(page, "确认重命名")
    last.get_by_text("牌" * 40).wait_for()
    check_layout(page, last)
    click(last, "载入")
    save(page)
    rows = store.saves()
    assert len(rows) == 200 and rows[0]["id"] == "1" and rows[0]["title"] == "牌" * 40
    assert store.load("1")[0].board == raw["end"]["game"]["board"]
    exit_game(page)
    menu(page)


def rank_awards(page, store):
    # Heads-up duels yield eight distinct places. A full-table shove ties six
    # seats for third, so a badge chosen by row index would be wrong.
    awards = {}
    for limit, seed, hero in [(2, 7, 1), (8, 4, 2)]:
        game = Game(dict(stack=1000, small=100, interval=2, bots=["normal"] * 7), seed)
        while True:
            while not game.done:
                legal = game.legal()
                if len(game.contenders()) > limit and legal["fold"]:
                    game.act("fold")
                else:
                    game.act("allin" if legal["allin"] else "call")
            if len(game.alive()) == 1:
                break
            game.start()
        store.save(game, hero > 1)
        click(page, "加载存档")
        row = page.locator(".save-load.complete").first
        row.get_by_text(f"已完赛 · 第 {hero} 名").wait_for()
        badge = row.locator(".pixel-cup").inner_html()
        row.click()
        result = page.locator(".saved-result")
        result.locator(".ranking").first.wait_for()
        ranks = list(range(1, 9)) if limit == 2 else [1, 2] + [3] * 6
        assert result.locator(".ranking span").all_inner_texts() == [
            f"#{rank}" for rank in ranks
        ]
        icons = result.locator(".ranking .pixel-cup").evaluate_all(
            "icons=>icons.map(svg=>svg.innerHTML)"
        )
        for rank, icon in zip(ranks, icons, strict=True):
            assert icon and awards.setdefault(rank, icon) == icon
        assert result.locator("h2 .pixel-cup").inner_html() == badge == awards[hero]
        click(page, "返回存档列表")
        close(page)
    assert len(set(awards.values())) == 8


def result_recovery():
    with browser_game(HeadsUp) as (s, browser, url):
        page = browser.new_page(viewport={"width": 1280, "height": 720})
        page.set_default_timeout(8000)
        errors = []
        page.on("pageerror", lambda err: errors.append(str(err)))
        page.goto(url)
        start_game(page)
        page.locator(".bar .all").click()
        with patch.object(
            s.store.slots, "write", side_effect=sqlite3.OperationalError("private")
        ):
            click(page, "确认全下")
            click(page, "跳过演出")
            page.get_by_text("自动保存失败，请手动保存").wait_for()
            assert not s.store.saves()
            assert "private" not in page.locator("body").inner_text()
        stats = s.store.journal.stats()
        click(page.locator(".end"), "返回主菜单")
        click(page, "继续游戏")
        click(page, "手动保存")
        page.get_by_text("已保存当前牌局").wait_for()
        (result,) = s.store.saves()
        assert result["rank"] == 2
        click(page.locator(".end"), "返回主菜单")
        menu(page)
        version = s.version
        click(page, "加载存档")
        row = page.locator(".saves li").first
        row.get_by_text("已完赛 · 第 2 名").wait_for()
        updated = s.store.slots.rename(result["id"], result["revision"], "新名称")
        click(row, "查看结果")
        page.locator(".saves [role=alert]").wait_for()
        row.get_by_text("新名称").wait_for()
        assert not page.locator(".saved-result").count()
        click(row, "查看结果")
        page.locator(".saved-result .ranking").first.wait_for()
        page.screenshot(path=QA / "saved-result.png", animations="disabled")
        click(page, "返回存档列表")
        click(row, "重命名")
        page.get_by_role("textbox").fill("牌" * 40)
        click(page, "确认重命名")
        row.get_by_text("牌" * 40).wait_for()
        check_layout(page, row)
        assert s.store.saves()[0]["rank"] == updated["rank"]

        # A response arriving after the result was closed must not restore it.
        held = []
        page.route("**/saves/*/result?*", held.append, times=1)
        click(row, "查看结果")
        page.get_by_text("正在读取结果…").wait_for()
        assert len(held) == 1
        page.keyboard.press("Escape")
        page.locator(".saved-result").wait_for(state="detached")
        click(row, "删除")
        held[0].continue_()
        page.get_by_role("alertdialog").wait_for()
        click(page, "确认删除")
        page.get_by_text("暂无存档").wait_for()
        assert not page.locator(".saved-result").count()
        assert s.version == version and s.game is None
        assert s.store.journal.stats() == stats and not s.store.saves()
        close(page)
        rank_awards(page, s.store)
        assert not errors, errors


def exit_during_failed_runout():
    with browser_game(HeadsUp) as (s, browser, url):
        a, b = (browser.new_page() for _ in range(2))
        for page in (a, b):
            page.set_default_timeout(8000)
            page.goto(url)
        menu(a, b)
        start_game(a)
        save(a)
        (old,) = s.store.saves()
        with patch.object(
            s.store.slots, "write", side_effect=sqlite3.OperationalError("private")
        ):
            b.locator(".bar .all").click()
            click(b, "确认全下")
            b.locator(".equity").first.wait_for()
            assert not s.state()["save_error"] and not s.state()["saved_current"]
            exit_game(b)
            for page in (a, b):
                page.get_by_text("自动保存失败，请手动保存").wait_for()
                page.locator(".end .ranking").first.wait_for()
                assert not page.get_by_text("已保存当前牌局").count()
                assert not page.locator(".lobby").count()
            assert s.store.saves() == [old] and not s.store.load(old["id"])[0].done
        click(b, "手动保存")
        b.get_by_text("已保存当前牌局").wait_for()
        (final,) = s.store.saves()
        assert final["rank"] == 2 and final["id"] == old["id"]
        assert s.store.journal.stats()["totals"]["finished"] == 1


def run():
    with browser_game(delay=lambda: 60) as (session, browser, url):
        page = browser.new_page(viewport={"width": 1280, "height": 720})
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.set_default_timeout(8000)
        page.goto(url)
        menu(page)
        store = session.store
        fresh, old = overwrite(page, store)
        renamed = edit(page, store, fresh, old)
        stale_and_delete(page, store, url, renamed)
        legacy_and_layout(page, store)
        assert not errors, errors
        print(
            "Save identity, keyboard, conflicts, lost response and 200 legacy slots passed."
        )
    result_recovery()
    exit_during_failed_runout()


if __name__ == "__main__":
    run()
