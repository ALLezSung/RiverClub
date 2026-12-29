"""Repeat complete hands, table changes and saved replay mounts in one tab.

Use --seconds 1800 --hands 3 for a half-hour run. No personal data or paid calls.
Sample at the same settled menu after explicit GC, never in the middle of a deal.
"""

import argparse
import json
from time import perf_counter

from backend.poker.analysis.archive import capture
from backend.poker.engine import Game
from backend.poker.engine.settings import STYLES
from backend.poker.session import Session

from .edge import browser_game, start_game
from .performance_qa import click, leave
from .presentation_qa import MONITOR
from .workspace import QA

WATCH = """()=>{
  const timers=new Set(),intervals=new Set(),frames=new Set();
  const original=[setTimeout,clearTimeout,setInterval,clearInterval,requestAnimationFrame,cancelAnimationFrame];
  window.setTimeout=function(fn,ms,...args) {
    if(typeof fn!=='function')return original[0].call(window,fn,ms,...args);
    const id=original[0].call(window,(...params)=>{timers.delete(id);fn(...params)},ms,...args);
    timers.add(id);return id
  };
  window.clearTimeout=id=>{timers.delete(id);intervals.delete(id);original[1].call(window,id)};
  window.setInterval=(...args)=>{const id=original[2].call(window,...args);intervals.add(id);return id};
  window.clearInterval=id=>{timers.delete(id);intervals.delete(id);original[3].call(window,id)};
  window.requestAnimationFrame=fn=>{
    const id=original[4].call(window,t=>{frames.delete(id);fn(t)});
    frames.add(id);return id
  };
  window.cancelAnimationFrame=id=>{frames.delete(id);original[5].call(window,id)};
  let textures=[],canvases=[],created=0;
  for (const type of [WebGLRenderingContext,WebGL2RenderingContext]){
    const create=type.prototype.createTexture;
    type.prototype.createTexture=function(...args){
      const tex=create.apply(this,args);
      if(tex){textures.push(new WeakRef(tex));created++}
      return tex;
    }
  }
  const gl=HTMLCanvasElement.prototype.getContext;
  HTMLCanvasElement.prototype.getContext=function(...args){
    if (args[0].includes('webgl'))canvases.push(new WeakRef(this));
    return gl.apply(this,args);
  };
  window.sample=()=>{
    textures=textures.filter(x=>x.deref());
    canvases=canvases.filter(x=>x.deref());
    const out={
      created,liveTextures:textures.length,webglCanvases:new Set(canvases.map(ref=>ref.deref())).size,
      frames:frames.size,intervals:intervals.size,timeouts:timers.size,
      audio:audioLog.active,peakAudio:audioLog.max,
      tableNodes:document.querySelectorAll('.scene,.rail,.counter,.review-stage,.seat').length,
      nodes:document.querySelectorAll('*').length
    };
    audioLog.hits=[];audioLog.loops=[];
    return out;
  };
}"""


class LongSession(Session):
    turn = 0

    def __init__(self, store):
        super().__init__(store, delay=lambda: 0.14)
        store.effects(dict(speed=2))
        g = Game(dict(small=100, stack=20000, bots=["normal"] * 7, interval=20), 9)
        while not g.done:
            g.act("check" if g.legal()["check"] else "call")
        store.journal.star("anchor", capture(g))

    def command(self, cmd):
        if cmd.get("op") == "new" and self.version == cmd.get("version"):
            n = 2 + self.turn % 7
            bots = [
                ("easy", "normal", "hard")[(self.turn + i) % 3] for i in range(n - 1)
            ]
            styles = [STYLES[(self.turn + i) % 8] for i in range(n - 1)]
            self.replace(
                Game(
                    dict(small=100, stack=20000, bots=bots, styles=styles, interval=20),
                    71237 + self.turn,
                ),
                new=True,
            )
            self.turn += 1
        else:
            super().command(cmd)


def play(page, hands):
    start_game(page)
    # Returning an ElementHandle for each canvas pins detached tables until
    # the automation context closes. Locator waits do not keep such handles.
    page.locator(".scene canvas").wait_for()
    page.locator(".rail:empty").wait_for()
    for _ in range(100 * hands):
        result = page.wait_for_function(
            """()=>{
          if(document.querySelector('.end .wide'))return "end";
          const bar=document.querySelector('.bar');
          if (!bar)return;
          if(bar.querySelector('.result') && !bar.innerText.includes("跳过演出"))return "next";
          if(bar.querySelector('.moves button.mint:enabled'))return "free";
          if(bar.querySelector('.moves button.red:enabled'))return "fold";
        }""",
            polling=90,
        )
        action = result.json_value()
        result.dispose()
        if action == "end":
            page.locator(".end .wide").click()
            page.locator("nav .gold:enabled").wait_for()
            return
        if action == "next":
            hands -= 1
            if not hands:
                leave(page)
                return
            click(page, "下一手")
            page.locator(".bar .result").wait_for(state="detached")
        else:
            page.locator(
                ".moves button.mint" if action == "free" else ".moves button.red"
            ).click()
        page.wait_for_timeout(80)
    raise AssertionError("No progress")


def replay(page):
    click(page, "玩家档案")
    page.get_by_role("tab", name="历史对局").click()
    click(page, "复盘")
    page.locator(".review-stage .scene canvas").wait_for()
    click(page, "全知视角")
    page.locator(".shown").first.wait_for()
    click(page, "下一步")
    page.locator(".review-controls button:first-child:enabled").wait_for()
    click(page, "历史对局")
    click(page, "主菜单")
    page.locator("nav .gold:enabled").wait_for()


def sample(page, cdp):
    page.mouse.move(4, 4)
    page.wait_for_timeout(1180)
    for _ in range(2):
        cdp.send("HeapProfiler.collectGarbage")
        page.wait_for_timeout(130)
    metrics = {
        r["name"]: r["value"] for r in cdp.send("Performance.getMetrics")["metrics"]
    }
    result = page.evaluate("sample()")
    result.update(
        heapMiB=round(metrics["JSHeapUsedSize"] / 2**20, 2),
        listeners=int(metrics["JSEventListeners"]),
        documents=int(metrics["Documents"]),
        domNodes=int(metrics["Nodes"]),
    )
    return result


def run(seconds, cycles, hands):
    with browser_game(LongSession) as (session, browser, url):
        page = browser.new_page(viewport={"width": 1366, "height": 768})
        cdp = page.context.new_cdp_session(page)
        cdp.send("Performance.enable")
        page.set_default_timeout(27000)
        page.add_init_script("(" + MONITOR + ")();(" + WATCH + ")()")
        errors = []
        page.on("pageerror", lambda ex: errors.append(str(ex)))
        page.on(
            "console",
            lambda msg: (
                errors.append(msg.text)
                if "too many active webgl" in msg.text.lower()
                else None
            ),
        )
        page.goto(url)
        start = perf_counter()
        history = []
        report = dict(
            version=session.policy.version,
            edge=browser.version,
            seed=71237,
            window=[1366, 768],
            speed=2,
            delay=0.14,
            observations=history,
        )
        while session.turn < cycles or perf_counter() - start < seconds:
            play(page, hands)
            replay(page)
            if (
                session.turn % 7 in (0, 1)
                or session.turn == cycles
                or perf_counter() - start >= seconds > 0
            ):
                row = sample(page, cdp)
                row.update(
                    cycles=session.turn,
                    seconds=round(perf_counter() - start, 2),
                    hands=session.store.journal.stats()["totals"]["hands"],
                )
                history.append(row)
                (QA / "endurance.json").write_text(
                    json.dumps(report, indent=2) + "\n", encoding="utf-8"
                )
                print(json.dumps(row), flush=True)
                assert (
                    row["audio"] == 1
                    and row["peakAudio"] <= 12
                    and not row["tableNodes"]
                )
                assert (
                    row["frames"] <= 3
                    and row["intervals"] <= 2
                    and row["timeouts"] <= 4
                ), row
                assert not errors, errors
        cdp.detach()
        with session.store.db() as db:
            assert db.execute("select count(*) from career").fetchone()[0] == 1
            assert db.execute("select count(*) from favorites").fetchone()[0] == 1
        if len(history) > 2:
            warm = history[1]
            last = history[-1]
            for key, limit in (
                ("liveTextures", 4),
                ("webglCanvases", 2),
                ("heapMiB", 6),
                ("listeners", 16),
            ):
                assert last[key] - warm[key] <= limit, (key, warm, last)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--cycles", type=int, default=7)
    ap.add_argument("--hands", type=int, default=1)
    ap.add_argument("--seconds", type=int, default=0)
    args = ap.parse_args()
    run(args.seconds, args.cycles, args.hands)
