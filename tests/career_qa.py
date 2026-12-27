"""End-to-end check using only synthetic hands and an isolated database."""

from random import Random

from backend.poker.analysis.archive import capture
from backend.poker.analysis.career import Result
from backend.poker.engine import Game
from backend.poker.engine.settings import STYLES

from .edge import browser_game
from .presentation_qa import HeadsUp
from .workspace import QA, SIZES


class WithBook(HeadsUp):
    def __init__(self, store):
        super().__init__(store)
        store.effects(dict(speed=2))
        rng = Random(12)
        for seed in range(240):
            g = Game(
                dict(
                    stack=rng.choice([1500, 4000, 10000, 20000]),
                    small=100,
                    bots=["normal"] * (1 + seed % 7),
                    interval=20,
                ),
                seed,
            )
            while not g.done:
                legal = g.legal()
                choices = ["check" if legal["check"] else "call"] * 4
                if legal["minimum"]:
                    choices += ["raise"]
                if legal["fold"]:
                    choices += ["fold"] * 3
                g.act(rng.choice(choices), legal["minimum"] or 0)
            store.journal.record(
                str(seed), "" if not seed % 11 else "initial", Result.from_game(g)
            )
        g = Game(
            dict(
                stack=20000,
                small=100,
                interval=20,
                bots=["normal"] * 7,
                styles=list(STYLES)[1:],
            ),
            9,
        )
        g.act("raise", 600)
        while not g.done:
            g.act("check" if g.legal()["check"] else "call")
        store.journal.star("review8", capture(g))


BOUNDS = """()=>{
 const issues=[]
 for(const node of document.querySelectorAll('.book-head button,.vault .tabs button,.review-head button,.review-controls button,.review-controls input,.seat,.table .hole,.backs,.slots,.bar,.matrix,.hand-detail,.review-notes')){
    const r=node.getBoundingClientRect()
    if(r.x<0||r.y<0||r.right>innerWidth+1||r.bottom>innerHeight+1)issues.push('overflow '+node.className)
    if(node.matches('input,button')&&!node.disabled&&!node.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)))issues.push('occluded '+node.innerText)
 }
 const head=document.querySelector('.review-head')?.getBoundingClientRect()
 if(head)for(const node of document.querySelectorAll('.backs')){
    if(node.getBoundingClientRect().y<head.bottom-1)issues.push('overlap head')
 }
 if(document.querySelector('.book-content')?.scrollWidth>document.querySelector('.book-content')?.clientWidth+1)issues.push('horizontal')
 return issues
}"""


def run():
    with browser_game(WithBook) as (session, browser, url):
        page = browser.new_page(viewport=dict(width=1280, height=720))
        page.set_default_timeout(7200)
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))

        def click(text):
            page.get_by_text(text, exact=True).first.click()

        def snap(name):
            page.screenshot(path=QA / (name + ".png"))

        def sizes(name):
            for w, h in SIZES:
                page.set_viewport_size(dict(width=w, height=h))
                page.wait_for_timeout(65)
                if issues := page.evaluate(BOUNDS):
                    errors.append((name, w, issues))
                if w in (1280, 1920):
                    snap(name + str(w))
            page.set_viewport_size(dict(width=1280, height=720))

        page.goto(url)
        page.wait_for_selector("nav button:enabled")
        page.evaluate("document.fonts.ready")
        page.wait_for_timeout(530)
        snap("main-menu")
        click("新游戏")
        page.wait_for_selector(".rail:empty")
        page.locator(".all").click()
        click("确认全下")
        click("跳过演出")
        page.wait_for_selector(".end")
        click("收藏本手")
        page.wait_for_selector(".end .kept")
        page.locator(".end .wide").click()
        click("玩家档案")
        page.wait_for_selector(".overview")
        assert "241" in page.locator(".overview").inner_text()
        sizes("career")
        click("行为分析")
        click("翻前")
        snap("behavior")
        click("翻后")
        assert "W$SD" in page.locator(".behavior").inner_text()
        click("下注偏好")
        click("位置与深度")
        click("手牌与摊牌")
        snap("groups")
        click("起手牌")
        assert page.locator(".matrix>div").count() == 169
        assert (
            page.locator(".unseen").count() > 0 and page.locator(".dealt").count() > 70
        )
        assert page.locator(".heatmap button").count() == 3
        for mode in ["平均收益", "总收益", "主动入池率"]:
            page.get_by_role("button", name=mode, exact=True).click()
        page.locator('[aria-label="ATo"]').hover()
        assert page.locator(".hand-detail strong").inner_text() == "ATo"
        sizes("heatmap")
        click("历史对局")
        page.wait_for_selector(".saved-hand")
        assert page.locator(".saved-hand").count() == 2
        page.get_by_label("重命名").first.click()
        page.get_by_label("收藏名称").fill("最后的单挑")
        page.get_by_label("保存名称").click()
        page.get_by_text("最后的单挑").wait_for()
        snap("history")
        page.get_by_role("button", name="复盘", exact=True).last.click()
        page.wait_for_selector(".review-stage .scene canvas")
        assert page.locator(".seat").count() == 8 and not page.locator(".shown").count()
        assert page.locator(".pot b").inner_text() == "300"
        page.evaluate("window.originalTable=document.querySelector('.scene canvas')")
        original = page.locator(".review-notes dl").inner_text()
        option = page.locator(".local-ref b").inner_text()
        assert option
        click("全知视角")
        page.wait_for_selector(".shown")
        assert page.locator(".shown").count() == 7
        assert (
            page.locator(".review-notes dl").inner_text() == original
            and page.locator(".local-ref b").inner_text() == option
        )
        sizes("omniscient")
        click("全知视角")
        page.wait_for_selector(".review-stage .scene canvas")
        assert not page.locator(".shown").count()
        assert page.evaluate(
            "window.originalTable===document.querySelector('.scene canvas')"
        )
        click("下一步")
        page.wait_for_selector(".review-controls button:first-child:enabled")
        click("上一步")
        click("播放")
        page.wait_for_timeout(1030)
        click("暂停")
        assert int(page.get_by_label("复盘进度").input_value()) >= 1
        page.get_by_label("复盘进度").press("End")
        page.get_by_text("实际净盈亏", exact=True).wait_for()
        assert page.locator(".slots .filled").count() == 5
        snap("replay-final")
        click("历史对局")
        click("生涯总览")
        with page.expect_download() as dl:
            click("导出 CSV")
        assert "VPIP" in dl.value.path().read_text(encoding="utf-8-sig")
        click("清空统计")
        click("继续")
        click("取消")
        assert "241" in page.locator(".overview").inner_text()
        click("清空统计")
        click("继续")
        click("确认清空")
        page.wait_for_selector("article[role=alertdialog]", state="detached")
        assert session.store.journal.stats()["totals"]["hands"] == 0
        click("历史对局")
        page.get_by_text("最后的单挑").wait_for()
        assert len(session.store.journal.recent()["items"]) == 2

        # One damaged record must not prevent viewing the remaining page.
        journal = session.store.journal
        saved = journal.get("review8")
        for index in range(23):
            journal.star(f"extra{index}", saved)
        with session.store.db() as db:
            db.execute("update favorites set summary='{}', hand='{}' where id='extra6'")
        click("生涯总览")
        click("历史对局")
        page.locator(".favorites [role=alert]").wait_for()
        assert page.locator(".saved-hand").count() == 23
        click("下一页")
        page.locator(".pager:has-text('第 2 页')").wait_for()
        assert page.locator(".saved-hand").count() == 1
        click("复盘")
        page.wait_for_selector(".review-stage .scene canvas")
        click("历史对局")
        page.locator(".pager:has-text('第 2 页')").wait_for()
        assert page.locator(".saved-hand").count() == 1
        click("主菜单")
        page.wait_for_selector("nav")
        # Aggregates and individual replays are independent resources.
        page.route(
            "**/api/career",
            lambda route: route.fulfill(status=503, json={"detail": "统计暂不可用"}),
        )
        click("玩家档案")
        page.get_by_text("统计暂不可用").wait_for()
        assert not page.get_by_text("清空损坏的统计").count()
        click("历史对局")
        page.locator(".saved-hand").first.wait_for()
        assert page.get_by_text("统计暂不可用").count() == 0
        click("主菜单")
        page.unroute("**/api/career")

        # Only verified corruption may offer the existing two-step reset.
        with session.store.db() as db:
            db.execute("update career set value='{'")
        click("玩家档案")
        click("清空损坏的统计")
        click("继续")
        click("取消")
        with session.store.db() as db:
            assert db.execute("select value from career").fetchone()[0] == "{"
        click("清空损坏的统计")
        click("继续")
        click("确认清空")
        page.locator(".overview").wait_for()
        assert not page.locator(".book-content [role=alert]").count()
        assert journal.stats()["totals"]["hands"] == 0
        assert journal.get("review8") == saved
        click("主菜单")
        assert not errors, errors
        print(
            "Career, stats, matrix, last-hand star, rename, all replay controls, CSV and clear passed. 3x6 viewport checks."
        )


if __name__ == "__main__":
    run()
