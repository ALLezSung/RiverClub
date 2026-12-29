"""Real browser frames, extreme side-pot runout, visibility and input latency.

Only the deal and opponent pauses are controlled. Use --shots for diagnostics,
without it for the reported timing run. No real database is opened.
"""

import json
import sys

from backend.poker.engine import Game
from backend.poker.session import Session

from .edge import browser_game, start_game
from .presentation_qa import MONITOR
from .scenarios import royal_table
from .workspace import QA


def passive(view, *_):
    return ("check" if view["legal"]["check"] else "call", 0)


class PerfTable(Session):
    royal = False
    n = 6

    def __init__(self, store):
        super().__init__(store, delay=lambda: 0.36, local_choice=passive)

    def command(self, cmd):
        if cmd.get("op") == "new" and cmd.get("version") == self.version:
            if self.royal:
                g = royal_table()
            else:
                options = dict(
                    small=100, stack=20_000, interval=20, bots=["normal"] * (self.n - 1)
                )
                g = next(x for k in range(100) if (x := Game(options, k)).actor == 0)
            self.replace(g, new=True)
        else:
            super().command(cmd)


TRACK = """() => {
const monitor=window.framesQA={active:false,seen:[],visibility:[],steps:[],inputs:[]};
const Audio=window.AudioContext;
window.AudioContext=class extends Audio {
 constructor(...args){super(...args);window.qaAudio=this;}
};
document.addEventListener('visibilitychange',()=>{
  monitor.visibility.push([document.visibilityState,performance.now()]);
});
const frames=[];
let stamp=0;
let observer;
if (PerformanceObserver.supportedEntryTypes.includes('longtask')) {
 observer=new PerformanceObserver(list=>{
   if(monitor.active)for(const item of list.getEntries())monitor.tasks.push(item.duration)
 });
 observer.observe({type:'longtask'});
}
function tick(ts){
 if(!monitor.active)return;
 if(document.querySelector(".app.limited")) monitor.limited++;
 if(stamp) frames.push(ts-stamp);
 stamp=ts;
 const active=document.querySelector('.pot.awarding');
 if(active){
   const i=Number(active.dataset.pool);
   if(monitor.seen.at(-1)!==i)monitor.seen.push(i);
   const counter=document.querySelector('[data-seat="0"] .counter');
   const n=counter&&Number(counter.innerText.replace(/,/g,''));
   if(n!=null && n!==monitor.steps.at(-1))monitor.steps.push(n);
 }
 requestAnimationFrame(tick);
}
function summary(samples){
 const a=[...samples].sort((a,b)=>a-b);
 const q=f=>Number((a[Math.floor(f*a.length)]||0).toFixed(3));
 return {n:a.length,p50_ms:q(.50),p95_ms:q(.95),p99_ms:q(.99),max_ms:Number((a.at(-1)||0).toFixed(3))};
}
window.begin=()=>{
 monitor.active=true;monitor.limited=0;monitor.tasks=[];monitor.seen=[];monitor.steps=[];stamp=0;
 frames.length=0;
 requestAnimationFrame(tick);
};
window.finish=()=>{
 monitor.active=false;
 const elapsed=frames.reduce((a,b)=>a+b,0);
 return {...summary(frames),fps:Number((1000*frames.length/elapsed).toFixed(2)),
   seconds:Number((elapsed/1000).toFixed(3)),over33:frames.filter(d=>d>33.5).length,
   limitedFrames:monitor.limited,longTasks:summary(monitor.tasks),pools:monitor.seen,steps:monitor.steps.length,
   backwards:monitor.steps.filter((x,i,a)=>i&&x<a[i-1]).length,
   lastAmount:monitor.steps.at(-1)};
};
window.inputQA=async()=>{
 const actions=[...document.querySelectorAll('.amount button')];
 if(actions.map(b=>b.innerText).join('|')!=='MIN|½ POT|¾ POT|POT')throw new Error('Raise presets');
 const box=document.querySelector('.amount input[type=number]');
 const timing=[];
 for(let i=0;i<40;i++){
   await new Promise(r=>setTimeout(r,31));
   const before=box.value;
   const start=performance.now();
   actions[i%2===0?actions.length-1:0].click();
   await new Promise(r=>requestAnimationFrame(r));
   if(box.value===before)throw new Error('Amount unchanged');
   timing.push(performance.now()-start);
 }
 return summary(timing);
}
}"""


GPU = """() => {
 const c=document.querySelector('.scene canvas');
 const gl=c.getContext('webgl2') || c.getContext('webgl');
 if(!gl)return 'Canvas2D fallback';
 const ext=gl.getExtension('WEBGL_debug_renderer_info');
 return gl.getParameter(ext?ext.UNMASKED_RENDERER_WEBGL:gl.RENDERER);
}"""


def click(page, text):
    page.get_by_role("button", name=text, exact=True).first.click()


def leave(page):
    page.locator(".hud").get_by_role("button", name="回到主菜单").click()
    click(page, "确认离开")
    page.locator("nav .gold:enabled").wait_for()


def background(page):
    """Use the browser lifecycle transition itself when supported by Edge."""
    before = page.evaluate("[audioLog.loops.length,audioLog.hits.length]")
    cdp = page.context.new_cdp_session(page)
    cdp.send("Page.enable")
    cdp.send("Page.setWebLifecycleState", dict(state="frozen"))
    page.wait_for_timeout(850)
    cdp.send("Page.setWebLifecycleState", dict(state="active"))
    page.wait_for_timeout(350)
    states = page.evaluate("framesQA.visibility.map(v=>v[0])")
    # Some headless builds do not send hidden for a foreground target.
    method = "CDP frozen/active"
    if "hidden" not in states:
        method = "simulated visibilitychange"
        page.evaluate("""() => {
         Object.defineProperty(document,'hidden',{configurable:true,value:true});
         document.dispatchEvent(new Event('visibilitychange'));
        }""")
        page.wait_for_function(
            "qaAudio.state==='suspended' && !document.querySelector('.night-air')"
        )
        page.evaluate("""() => {
         delete document.hidden;
         document.dispatchEvent(new Event('visibilitychange'));
        }""")
    page.wait_for_function(
        """qaAudio.state==='running' && !document.hidden &&
           !document.querySelector('.night-air') &&
           getComputedStyle(document.querySelector('.sky canvas')).transform==='none'"""
    )
    assert page.evaluate("[audioLog.loops.length,audioLog.hits.length]") == before
    cdp.detach()
    return {"method": method, "states": states, "audioReplay": False}


def hover_cards(page):
    # Measure on the settled seven-pot board without screenshot I/O.
    centers = page.locator(".slots i.filled").evaluate_all(
        """cards=>cards.map(el=>{
          const r=el.getBoundingClientRect();
          return [r.x+r.width/2,r.y+r.height/2];
        })"""
    )
    assert len(centers) == 5
    page.evaluate("begin()")
    for x, y in centers * 3:
        page.mouse.move(x, y)
        page.wait_for_timeout(190)
    page.mouse.move(5, 5)
    page.wait_for_timeout(200)
    return page.evaluate("finish()")


def run(shots=False):
    with browser_game(PerfTable) as (session, browser, url):
        page = browser.new_page(viewport=dict(width=1920, height=1080))
        page.set_default_timeout(20000)
        errors = []
        page.on("pageerror", lambda err: errors.append(str(err)))
        page.add_init_script("(" + MONITOR + ")();(" + TRACK + ")()")
        page.goto(url)
        page.locator("nav button:enabled").first.wait_for()
        start_game(page)
        page.locator(".scene canvas").wait_for()
        page.locator(".rail:empty").wait_for()
        page.wait_for_function("qaAudio.state==='running'&&audioLog.loops.length")
        page.wait_for_timeout(650)
        assert page.locator(".seat").count() == 6
        report = dict(
            edge=browser.version,
            gpu=page.evaluate(GPU),
            size=[1920, 1080],
            speed=1,
            decor=True,
        )
        page.evaluate("begin()")
        page.wait_for_timeout(4400)
        report["ordinary"] = page.evaluate("finish()")
        report["inputs"] = page.evaluate("inputQA()")
        page.wait_for_timeout(370)
        report["visibility"] = background(page)
        page.evaluate("begin()")
        page.locator(".moves .mint").click()
        page.locator(".slots .filled:nth-child(3)").wait_for()
        page.locator(".rail:empty").wait_for()
        page.wait_for_timeout(260)
        report["active"] = page.evaluate("finish()")
        print("Normal", report, flush=True)
        leave(page)
        session.royal = True
        page.evaluate("begin()")
        start_game(page)
        page.locator(".scene canvas").wait_for()
        page.locator(".rail:empty").wait_for()
        page.wait_for_timeout(380)
        page.locator(".all").click()
        click(page, "确认全下")
        page.locator(".equity:visible").first.wait_for()
        page.locator(".pot.awarding").wait_for()
        if shots:
            page.wait_for_timeout(220)
            page.screenshot(path=QA / "royal-award.png")
            page.locator(".rail .royal:visible").wait_for()
            page.wait_for_timeout(125)
            page.screenshot(path=QA / "royal-celebration.png")
        page.locator(".pot.awarding").wait_for(state="detached")
        page.locator(".rail:empty").wait_for()
        report["complex"] = page.evaluate("finish()")
        page.wait_for_timeout(420)
        report["audio"] = page.evaluate("({active:audioLog.active,max:audioLog.max})")
        print("Seven pots", report["complex"], report["audio"], flush=True)
        assert report["complex"]["pools"] == list(range(7))
        assert report["complex"]["backwards"] == 0
        assert report["complex"]["lastAmount"] == session.game.seats[0].chips
        assert report["audio"]["active"] == 1 and report["audio"]["max"] <= 12
        report["hover"] = hover_cards(page)
        assert page.locator(".counter").count() == 0 and not errors, errors
        output = QA / ("bench-shots.json" if shots else "bench.json")
        output.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
        )
        leave(page)


if __name__ == "__main__":
    run("--shots" in sys.argv)
