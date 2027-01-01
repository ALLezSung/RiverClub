"""Probe the live Web Audio graph under legal actions, elimination and a saved duel."""

from backend.poker.engine import Game
from backend.poker.session import Session

from .edge import browser_game, start_game


class SoundSession(Session):
    number = 0

    def command(self, cmd):
        if cmd.get("op") != "new" or cmd.get("version") != self.version:
            return super().command(cmd)
        self.number += 1
        if self.number == 7:
            # A human check immediately after the UI click at 2x speed.
            game = Game(dict(small=100, stack=1000, bots=["normal"], interval=20), 1)
            for move in ("call", "check", "check"):
                game.act(move)
            assert game.actor == 0 and game.legal()["check"]
            self.replace(game)
            return
        two = self.number == 1
        eliminate = self.number == 2
        self.delay = lambda: 0.57 if eliminate else 15
        self.replace(
            Game(
                dict(
                    small=100,
                    stack=700 if self.number == 6 else 1000,
                    bots=["normal"] * (1 if two else 2),
                    interval=20,
                ),
                0 if eliminate else 1,
            ),
            new=True,
        )


def planned(view, _mode, _seed):
    return ("fold" if view["actor"] == 1 else "allin", 0)


# Only inspect the platform audio calls. No hook into game code or state.
OBSERVE = """(()=>{
 const probe=window.probe={music:[],impact:[],gain:[],fades:[],banners:0,clicks:[]};
 const start=AudioBufferSourceNode.prototype.start;
 AudioBufferSourceNode.prototype.start=function(...args){
    if(this.loop) probe.music.push(Math.round(this.buffer.duration*10))
    else if(args[1]===2.97) probe.clicks.push(this.playbackRate.value)
    else if(args[1]===2.4) probe.impact.push(this.playbackRate.value)
    return start.apply(this,args)
 }
 const target=AudioParam.prototype.setTargetAtTime;
 AudioParam.prototype.setTargetAtTime=function(value,time,decay){
    if(decay===0.18)probe.filter=value
    if(decay===0.25)probe.send=value
    if(decay===0.025)probe.gain.push(value)
    return target.apply(this,arguments)
 }
 const fade=AudioParam.prototype.linearRampToValueAtTime;
 AudioParam.prototype.linearRampToValueAtTime=function(value,time){
    probe.fades.push(value)
    return fade.apply(this,arguments)
 }
 new MutationObserver(events=>{
    for(const ev of events) for(const node of ev.addedNodes)
       if(node.textContent==="最终单挑")probe.banners++
 }).observe(document,{childList:true,subtree:true})
})()"""


def run():
    with browser_game(SoundSession, local_choice=planned) as (session, browser, url):
        page = browser.new_page(viewport={"width": 1366, "height": 768})
        page.set_default_timeout(9500)
        page.add_init_script(OBSERVE)
        errors = []
        assets = []
        page.on(
            "request",
            lambda r: (
                assets.append(r.url.split("/audio/")[1]) if "/audio/" in r.url else None
            ),
        )
        page.on("pageerror", lambda err: errors.append(str(err)))
        settings = {"master": 73, "game": 62, "ui": 11, "music": 48, "speed": 2}
        assert page.request.post(url + "/api/effects", data=settings).ok
        page.goto(url)

        def click(text):
            page.get_by_role("button", name=text, exact=True).first.click()

        def leave():
            click("回到主菜单")
            click("确认离开")
            page.locator("nav button:enabled").first.wait_for()
            page.wait_for_function("probe.music.at(-1)===427")

        def deal():
            start_game(page)
            page.wait_for_function("probe.music.at(-1)===686")
            page.locator(".rail:empty").wait_for()
            page.wait_for_timeout(85)

        def sound(filter_hz, send):
            page.wait_for_function(f"probe.filter==={filter_hz} && probe.send==={send}")
            gains = page.evaluate("probe.gain.slice(-4)")
            assert all(
                abs(a - b) < 1e-6
                for a, b in zip(gains, [0.73, 0.62, 0.11, 0.48 * 0.85], strict=True)
            )

        page.locator("nav button:enabled").first.wait_for()
        assert not assets
        click("游戏设置")
        page.wait_for_function("probe.music.at(-1)===427")
        assert sorted(assets) == ["clips.json", "foley.wav", "neon.wav"]
        page.locator(".settings h2 button").click()
        deal()
        assert sorted(assets) == ["clips.json", "foley.wav", "neon.wav", "velvet.wav"]
        assert len(session.game.alive()) == 2
        sound(16000, 0)
        assert page.evaluate("probe.fades.slice(-3)") == [1, 0, 1]
        leave()
        deal()
        assert assets.count("velvet.wav") == assets.count("neon.wav") == 1
        page.locator(".bar .all").wait_for()
        assert session.game.seats[1].folded
        assert len(session.game.alive()) == 3
        sound(16000, 0)
        page.locator(".bar .all").click()
        click("确认全下")
        page.locator(".equity").first.wait_for()
        sound(630, 0.07)
        page.locator(".result").wait_for()
        page.locator(".rail:empty").wait_for()
        sound(9800, 0.23)
        assert len(session.game.alive()) == 2
        assert page.evaluate("probe.banners") == 1
        click("保存游戏")
        page.get_by_text("已保存当前牌局").wait_for()
        leave()
        click("加载存档")
        page.get_by_role("button", name="载入", exact=True).first.click()
        page.locator(".result").wait_for()
        sound(9800, 0.23)
        assert not page.locator(".rail>*").count()
        assert page.evaluate("probe.banners") == 1
        leave()
        # At a three-player 100/200 opening P=300, C=200. The big-raise
        # threshold is P+2C=700. At max=700 only the all-in bass should play.
        rates = []
        for amount, expected in [(699, 0), (700, 1.28), (701, 1.28), (700, 0.73)]:
            deal()
            page.get_by_label("目标总额").fill(str(amount))
            page.evaluate("probe.impact.length=0")
            page.locator(".move.gold").click()
            if expected == 0.73:
                click("确认全下")
            page.wait_for_function("!document.querySelector('.amount')")
            page.wait_for_timeout(420)
            hits = page.evaluate("probe.impact")
            assert len(hits) == int(expected > 0), (amount, hits)
            if hits:
                assert abs(hits[0] - expected) < 0.04, (amount, hits)
            rates.append(hits)
            leave()
        deal()
        page.evaluate("probe.clicks.length=0")
        page.locator(".moves .mint").click()
        page.wait_for_function("probe.clicks.filter(x=>x<0.8).length>=2")
        page.wait_for_timeout(130)
        assert len(page.evaluate("probe.clicks.filter(x=>x<0.8)")) == 2
        assert page.evaluate("probe.clicks.some(x=>x>1)")
        assert not errors, errors
        print(
            "Buses and fades, HU, fold, all-in, suspense, duel and reload passed. Impact rates:",
            rates,
        )


if __name__ == "__main__":
    run()
