"""Exercise the real Web Audio graph and the authoritative runout in Edge."""

import json

from backend.poker.engine import Game
from backend.poker.session import Session

from .edge import browser_game, start_game
from .workspace import QA


class HeadsUp(Session):
    def command(self, cmd):
        if cmd.get("op") == "new" and cmd.get("version") == self.version:
            # Deterministic two-pair victory for seat 1, with an all-in call by the hero.
            self.replace(
                Game(dict(small=100, stack=200, bots=["normal"], interval=20), 1),
                new=True,
            )
        else:
            super().command(cmd)


MONITOR = """()=>{
  window.audioLog={loops:[],hits:[],active:0,max:0};
  const start=AudioBufferSourceNode.prototype.start
  AudioBufferSourceNode.prototype.start=function(...args){
    const log=window.audioLog
    if(this.loop)log.loops.push([Math.round(this.buffer.duration*10),this.playbackRate.value])
    else log.hits.push([args[1],performance.now()])
    log.active++
    log.max=Math.max(log.max,log.active)
    this.addEventListener('ended',()=>log.active--)
    return start.apply(this,args)
  }
}"""


def check_audio(page):
    # Music, the shot bank and clip metadata load independently on first
    # gesture. Verify actual playback before the one-shot deal starts.
    hits = page.evaluate("audioLog.hits.length")
    page.get_by_role("button", name="游戏设置", exact=True).click()
    page.wait_for_function("audioLog.loops.length")
    for i in range(40):
        page.get_by_role("tab", name=("音效", "效果")[i % 2]).click()
        if page.evaluate("audioLog.hits.length") > hits:
            break
        page.wait_for_timeout(250)
    else:
        raise AssertionError("No Web Audio cues from the settings panel")
    page.keyboard.press("Escape")
    page.locator("article.settings").wait_for(state="detached")


def run():
    with browser_game(HeadsUp) as (session, browser, url):
        page = browser.new_page(viewport={"width": 1366, "height": 768})
        page.set_default_timeout(8200)
        page.add_init_script("(" + MONITOR + ")()")
        errors = []
        page.on("pageerror", lambda err: errors.append(str(err)))
        page.goto(url)

        def click(label):
            page.get_by_text(label, exact=True).first.click()

        def toggle(caption):
            page.get_by_role("switch", name=caption).click()

        def close():
            page.locator(".settings h2 button").click()

        def speed(to):
            page.get_by_label("动画速度").select_option(str(to))

        def settings():
            page.get_by_role("button", name="游戏设置", exact=True).first.click()

        def settled():
            page.wait_for_selector(".end")
            page.wait_for_function("audioLog.loops.some(x=>x[0]===288)")

        def shove():
            page.locator(".bar .all").click()
            click("确认全下")
            page.wait_for_selector(".equity:visible")

        def snap(name):
            page.screenshot(path=QA / (name + ".png"), animations="disabled")

        page.wait_for_selector("nav button:enabled")
        assert not page.evaluate("audioLog.loops")
        settings()
        page.wait_for_function("audioLog.loops.some(x=>x[0]===427)")
        click("音效")
        for i, text in enumerate(["主音量", "背景音乐", "游戏音效", "UI 音效"]):
            slider = page.get_by_label(text, exact=True)
            slider.press("Home")
            for _ in range(5 + i):
                slider.press("PageUp")
        snap("audio-settings")
        toggle("全部静音")
        page.wait_for_timeout(160)
        count = page.evaluate("audioLog.hits.length")
        click("效果")
        speed(0.5)
        toggle("CRT 滤镜")
        assert page.evaluate("audioLog.hits.length") == count
        snap("effects-settings")
        close()
        page.wait_for_function(
            "async()=>{const v=(await (await fetch('/api/menu')).json()).effects;return v.muted&&v.crt&&v.speed===0.5}"
        )
        page.reload()
        page.wait_for_selector(".home.crt")
        page.get_by_title("开启音效").click()
        page.wait_for_function("audioLog.loops.length===1")
        check_audio(page)
        start_game(page)
        page.wait_for_selector(".rail .flight")
        # Flights share the logical clock, including delayed cards and both
        # blinds. At half speed they interpolate at the display cadence.
        assert page.evaluate("""() => {
          const sprites = [...document.querySelectorAll(".rail .flight, .rail .flying-chips")];
          return sprites.some(el => el.matches(".flight")) && sprites.every(el => {
            const [a] = el.getAnimations();
            return a && a.playbackRate === 0.5 && a.startTime !== null;
          });
        }""")
        settings()
        toggle("装饰性特效")
        assert not page.locator(".night-air,.confetti").count()
        assert page.get_by_role("dialog").evaluate(
            "el => getComputedStyle(el).animationName === 'none'"
        )
        assert page.locator(".crt.shake").count()
        toggle("屏幕震动")
        assert not page.locator(".shake").count()
        toggle("装饰性特效")
        speed(2)
        close()
        page.wait_for_selector(".rail:empty")
        page.wait_for_timeout(220)
        assert page.locator(".hole img:visible").count() == 2
        # The deck shuffle fires once despite several changes of speed and detail.
        assert page.evaluate("audioLog.hits.filter(x=>x[0]===0).length") == 1
        assert page.evaluate("audioLog.loops.at(-1)[0]") == 686
        settings()
        speed(1)
        close()
        shove()
        assert not page.locator(".filled").count()
        assert not page.locator(".win,.out").count()
        assert page.locator(".equity:visible").count() == 2
        assert page.locator(".bar strong").inner_text() == "提前摊牌 · 翻牌前"
        snap("early-all-in")
        settings()
        toggle("装饰性特效")
        toggle("CRT 滤镜")
        assert not page.locator(".night-air,.crt,.shake,.confetti").count()
        speed(0.5)
        close()
        page.wait_for_selector(".filled:nth-child(3) img:visible")
        page.wait_for_selector(".equity:visible")
        # The server keeps dealing while the renderer encodes the screenshot.
        assert len(session.state()["game"]["board"]) == 3
        snap("flop-equity")
        # Reload a live runout. A reconnect receives no prior action batch.
        page.reload()
        page.wait_for_selector(".equity")
        assert not page.locator(".rail .all-in").count()
        assert not page.evaluate("audioLog.hits")
        settings()
        toggle("装饰性特效")
        speed(1.5)
        close()
        page.wait_for_selector(".pot.awarding")
        settings()
        toggle("装饰性特效")
        assert not page.locator(".night-air,.confetti").count()
        speed(2)
        close()
        settled()
        snap("podium")
        assert session.progress.records[0].hands == 1
        assert not page.locator(".rail>*").count()
        page.locator(".end .wide").click()
        page.wait_for_function("audioLog.loops.at(-1)[0]===427")
        start_game(page)
        page.wait_for_selector(".rail:empty")
        shove()
        initial = session.game.snapshot()
        click("跳过演出")
        settled()
        assert (
            initial == session.game.snapshot()
            and session.progress.records[1].hands == 1
        )
        assert not page.locator(".rail>*").count()
        page.wait_for_timeout(1600)
        log = page.evaluate("audioLog")
        assert log["active"] == 1 and log["max"] <= 12, log
        assert [scene for scene, _ in log["loops"]] == [686, 288, 427, 686, 288], log[
            "loops"
        ]
        assert all(rate == 1 for _, rate in log["loops"])
        page.locator(".end .wide").click()
        page.route("**/audio/*", lambda route: route.abort())
        page.reload()
        start_game(page)
        page.wait_for_selector(".rail:empty")
        shove()
        click("跳过演出")
        page.wait_for_selector(".end")
        assert not errors, errors
        print(
            "All-in, skip, restart, offline missing audio, independent settings. Last run:",
            json.dumps(log["loops"]),
            log["max"],
            flush=True,
        )


if __name__ == "__main__":
    run()
