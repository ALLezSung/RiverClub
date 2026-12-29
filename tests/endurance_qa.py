"""Repeat complete hands, table changes and saved replay mounts in one tab.

Use --profile short or targeted, or --seconds 1800 --hands 3 for a local soak.
Sample at the same settled menu after explicit GC, never in the middle of a deal.
"""

import argparse
import json
import os
from statistics import median
from time import perf_counter

from backend.poker.analysis.archive import capture
from backend.poker.engine import Game
from backend.poker.engine.settings import STYLES
from backend.poker.session import Session

from .edge import browser_game, start_game
from .performance_qa import click, leave
from .presentation_qa import MONITOR
from .workspace import QA

ROTATION = 7  # 2–8 players, once each.
MINIMUM = {"short": ROTATION, "targeted": 2 * ROTATION}
MAXIMUM = 3 * ROTATION
LIMITS = {"liveTextures": 4, "webglCanvases": 2, "heapMiB": 6, "listeners": 16}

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
            n = 2 + self.turn % ROTATION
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


def replay(page, targeted=False):
    click(page, "玩家档案")
    page.get_by_role("tab", name="历史对局").click()
    click(page, "复盘")
    page.locator(".review-stage .scene canvas").wait_for()
    click(page, "全知视角")
    page.locator(".shown").first.wait_for()
    click(page, "下一步")
    page.locator(".review-controls button:first-child:enabled").wait_for()
    if targeted:
        ready = page.locator('.review-stage[aria-busy="false"] .scene canvas')
        ready.wait_for()
        click(page, "上一步")
        ready.wait_for()
        progress = page.get_by_label("复盘进度")
        progress.press("End")
        ready.wait_for()
        assert progress.input_value() == progress.get_attribute("max")
        progress.press("Home")
        ready.wait_for()
        click(page, "全知视角")
        ready.wait_for()
        assert progress.input_value() == "0" and not page.locator(".shown").count()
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


def check_growth(warm, last):
    for key, limit in LIMITS.items():
        assert last[key] - warm[key] <= limit, (key, warm, last)


def growth_signals(history):
    """Count retained objects across a rotation and ignore isolated heap spikes."""
    window = history[-ROTATION:]
    signals = {}
    for key in LIMITS:
        values = [row[key] for row in window]
        if key == "heapMiB":
            # The first few seats warm up fonts and JS. After one rotation
            # the measured steady slope is much smaller than the initial one.
            rate = median(b - a for a, b in zip(values[2:], values[3:]))
            if rate >= (0.12 if len(history) == ROTATION else 0.06):
                signals[key] = round(rate, 3)
        else:
            delta = median(values[-3:]) - median(values[:3])
            if delta > 0:
                signals[key] = delta
    return signals


def checkpoint(history, profile):
    """Only complete rotations may pass. A time limit is never a pass condition."""
    n = len(history)
    if n % ROTATION or n < MINIMUM[profile]:
        return None
    check_growth(history[1], history[-1])
    check_growth(history[ROTATION - 1], history[-1])
    signals = growth_signals(history)
    if signals and n >= MAXIMUM:
        raise AssertionError(("Resource growth did not settle", signals))
    return signals


def run(seconds, cycles, hands, profile=None):
    if not __debug__:
        raise RuntimeError("Run checks without -O")
    if os.getenv("GITHUB_ACTIONS") == "true" and (
        seconds or cycles > MAXIMUM or hands > 2
    ):
        raise ValueError("Fixed-duration and extended runs are local only")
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
            profile=profile or "fixed",
            decisions=[],
            version=session.policy.version,
            edge=browser.version,
            seed=71237,
            window=[1366, 768],
            speed=2,
            delay=0.14,
            observations=history,
        )

        def save_report():
            (QA / "endurance.json").write_text(
                json.dumps(report, indent=2) + "\n", encoding="utf-8"
            )

        while profile or session.turn < cycles or perf_counter() - start < seconds:
            play(page, hands)
            replay(page, profile == "targeted")
            if (
                profile
                or session.turn % ROTATION in (0, 1)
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
                save_report()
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
                assert session.game is None and session.task is None
                assert session.pending is None and len(session.clients) == 1
                if profile:
                    assert session.turn == len(history)
                    signals = checkpoint(history, profile)
                    if signals is not None:
                        report["decisions"].append(
                            dict(cycles=session.turn, growth=signals)
                        )
                        if not signals:
                            break
                        print("Extending one rotation:", signals, flush=True)
        cdp.detach()
        with session.store.db() as db:
            assert db.execute("select count(*) from career").fetchone()[0] == 1
            assert db.execute("select count(*) from favorites").fetchone()[0] == 1
        if not profile and len(history) > 2:
            check_growth(history[1], history[-1])
        report["passed"] = True
        save_report()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", choices=MINIMUM)
    ap.add_argument("--cycles", type=int)
    ap.add_argument("--hands", type=int)
    ap.add_argument("--seconds", type=int)
    args = ap.parse_args()
    fixed = (args.seconds, args.cycles, args.hands)
    if any(value is not None for value in fixed):
        if (
            args.profile
            or (args.seconds or 0) < 0
            or any(n is not None and n < 1 for n in (args.cycles, args.hands))
        ):
            ap.error(
                "Use a profile or positive cycle/hand counts and nonnegative seconds"
            )
        run(args.seconds or 0, args.cycles or ROTATION, args.hands or 1)
    else:
        run(0, 0, 2 if args.profile == "targeted" else 1, args.profile or "short")
