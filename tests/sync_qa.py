"""Run python -m tests.sync_qa after building the client.

Two real Edge windows share one temporary server. Only the transport timing and
the unconnected model are controlled. All game and preference writes go through
the running application's normal HTTP and WebSocket paths.
"""

import asyncio
from threading import Event

from backend.poker.engine import Game
from backend.poker.session import Session

from .edge import browser_game, start_game
from .presentation_qa import MONITOR


class PausedModel(Session):
    """One saved heads-up hand with a model acting first, then a human turn."""

    def __init__(self, store):
        self.entered, self.release = Event(), Event()
        self.calls = 0
        # Ordinary new tables stay still while windows and responses race.
        super().__init__(store, decide=self.model, delay=lambda: 60)
        profile = store.set_profile("离线测试", "http://127.0.0.1:1/v1", "stub", "")
        settings = {
            "small": 100,
            "stack": 20000,
            "interval": 20,
            "bots": ["ai:" + profile],
        }
        game = next(g for g in (Game(settings, i) for i in range(50)) if g.actor == 1)
        store.save(game, False)

    async def model(self, profile, view):
        self.calls += 1
        self.entered.set()
        while not self.release.is_set():
            await asyncio.sleep(0.01)
        return "call", 0


# A gate can hold one outgoing request or one real response. Neither its body
# nor the order of messages on an individual WebSocket connection is altered.
WIRE = """() => {
  const q = window.syncQA = {connection:0, frames:[], commands:[]};
  const Socket = window.WebSocket;
  window.WebSocket = class extends Socket {
    constructor(...args) {
      super(...args);
      q.socket = this;
      const connection = ++q.connection;
      this.addEventListener("message", ({data}) => {
        const msg = JSON.parse(data);
        if ("game" in msg && msg.version) {
          q.frames.push({connection, version:msg.version,
                         cues:(msg.cues || []).map(c => c.kind)});
        }
      });
    }
  };
  const send = window.fetch.bind(window);
  window.fetch = async (input, init) => {
    const path = new URL(input instanceof Request ? input.url : input, location.href).pathname;
    let op;
    if (path === "/api/play" && init?.body) {
      op = JSON.parse(init.body).op;
      q.commands.push(op);
    } else if (path === "/api/effects" && init?.body) op = "effects";
    const gate = q.gate;
    if (!gate || gate.op !== op) return send(input, init);
    q.gate = null;
    const pause = () => new Promise(resolve => { q.resume = resolve; });
    if (gate.before) await pause();
    const response = await send(input, init);
    if (!gate.before) await pause();
    q.finished = true;
    return response;
  };
}"""


def hold(page, op, *, before=False):
    page.evaluate(
        "gate => { syncQA.gate = gate; syncQA.finished = false; }",
        {"op": op, "before": before},
    )


def release(page):
    page.evaluate("() => { syncQA.resume(); syncQA.resume = null; }")
    page.wait_for_function("syncQA.finished")


def click(page, text):
    page.get_by_role("button", name=text, exact=True).click()


def menu(*pages):
    for page in pages:
        page.wait_for_selector("nav .gold:enabled")


def exit_game(page):
    page.locator(".hud").get_by_role("button", name="回到主菜单").click()
    click(page, "确认离开")


def tables(a, b, session):
    start_game(b)
    for page in (a, b):
        page.wait_for_selector(".scene canvas")
        assert page.locator(".seat").count() == 6
    b.wait_for_function("audioLog.loops.length > 0")
    b.wait_for_selector(".rail:empty")
    assert not a.evaluate("audioLog.hits.length || audioLog.loops.length"), (
        "A window that never received a gesture started sound"
    )
    exit_game(b)
    menu(a, b)

    # A neither refreshes nor opens settings. Its old menu cannot replace B's
    # new preferences or inadvertently select a stale paid profile.
    click(b, "新游戏")
    b.locator(".fields select").first.select_option("8")
    b.get_by_label("电脑 1 风格").select_option("nit")
    click(b, "开始游戏")
    for page in (a, b):
        page.locator(".scene canvas").wait_for()
        assert page.locator(".seat").count() == 8
    exit_game(b)
    menu(a, b)
    start_game(a)
    for page in (a, b):
        page.wait_for_selector(".scene canvas")
        assert page.locator(".seat").count() == 8, "stale new-game preferences"
    assert session.game.settings["styles"][0] == "nit"
    assert len(session.store.settings()["bots"]) == 7

    a.locator(".hud").get_by_role("button", name="回到主菜单").click()
    a.wait_for_selector("article.exit")
    exit_game(b)
    menu(a, b)
    a.wait_for_selector("article.exit", state="detached")
    print("Passive window, fresh settings and expired exit dialog passed.")


def reconnect(page, session):
    page.mouse.move(4, 4)
    page.wait_for_selector(".rail:empty")
    # The last face-up flip / turn prompt can still be completing at rail:empty.
    page.wait_for_timeout(460)
    metrics = """() => [audioLog.hits.length, audioLog.loops.length,
                         syncQA.commands.length, syncQA.connection]"""
    before = page.evaluate(metrics)
    version, events = session.version, list(session.game.events)
    page.evaluate("syncQA.socket.close()")
    page.wait_for_function("n => syncQA.frames.at(-1)?.connection > n", arg=before[-1])
    newest = page.evaluate("syncQA.frames.at(-1)")
    assert newest["version"] == version and newest["cues"] == []
    # Give a wrongly replayed shuffle time to reach its first hit.
    page.wait_for_timeout(400)
    assert not page.locator(".rail>*").count()
    assert page.evaluate(metrics)[:3] == before[:3]
    assert (session.version, session.game.events) == (version, events)


def old_dialog_and_response(a, b, session):
    click(a, "加载存档")
    a.wait_for_selector("article.load .saves button")
    b.bring_to_front()
    hold(b, "new")
    start_game(b)
    b.wait_for_function("!!syncQA.resume")
    for page in (a, b):
        page.wait_for_selector(".scene canvas")
    a.wait_for_selector("article.load", state="detached")
    assert not a.locator(".saves button").count()
    assert len(session.game.seats) == 8
    assert b.evaluate("syncQA.frames.at(-1).cues.includes('deal')")
    reconnect(b, session)

    # B's POST is still in flight. A supersedes it through the normal UI.
    exit_game(a)
    menu(a, b)
    assert session.game is None and not b.locator(".scene").count()
    # Menu in B is already usable despite the hanging response. Its arrival
    # must not unlock the next distinct command before it even reaches HTTP.
    b.evaluate("syncQA.old = syncQA.resume; syncQA.resume = null")
    hold(b, "new", before=True)
    start_game(b)
    b.wait_for_function("!!syncQA.resume")
    b.evaluate("syncQA.old()")
    b.wait_for_function("syncQA.finished")
    b.wait_for_timeout(100)
    assert b.locator("nav .gold").is_disabled()
    b.evaluate("syncQA.finished=false")
    release(b)
    for page in (a, b):
        page.wait_for_selector(".scene canvas")
    exit_game(a)
    menu(a, b)
    assert b.evaluate("syncQA.commands.filter(x => x === 'new').length") == 4
    print("Expired load dialog, reconnect and stale game response passed.")


def effect_race(a, b, session):
    for page in (a, b):
        click(page, "游戏设置")
        page.get_by_role("tab", name="效果").click()

    def toggle(page, name):
        page.get_by_role("switch", name=name).click()

    def expect(page, *, decor, shake, crt):
        for name, value in [
            ("装饰性特效", decor),
            ("屏幕震动", shake),
            ("CRT 滤镜", crt),
        ]:
            state = str(value).lower()
            page.wait_for_selector(f'[aria-label="{name}"][aria-checked="{state}"]')

    # Two users touch distinct fields before the other write reaches SQLite.
    hold(a, "effects", before=True)
    toggle(a, "装饰性特效")
    a.wait_for_function("!!syncQA.resume")
    toggle(b, "CRT 滤镜")
    b.wait_for_function(
        "async () => (await (await fetch('/api/menu')).json()).effects.crt"
    )
    release(a)
    for page in (a, b):
        expect(page, decor=False, shake=True, crt=True)
    assert not session.store.effects()["decor"] and session.store.effects()["crt"]

    # An old HTTP acknowledgement arrives after a newer WebSocket update.
    hold(b, "effects")
    toggle(b, "屏幕震动")
    b.wait_for_function("!!syncQA.resume")
    expect(a, decor=False, shake=False, crt=True)
    toggle(a, "装饰性特效")
    a.wait_for_function(
        "async () => (await (await fetch('/api/menu')).json()).effects.decor"
    )
    release(b)
    for page in (a, b):
        expect(page, decor=True, shake=False, crt=True)
        page.locator(".settings h2 button").click()
    stored = session.store.effects()
    assert stored["decor"] and not stored["shake"] and stored["crt"]
    print("Concurrent distinct preference changes and delayed acknowledgements passed.")


def pending_save(a, b, session):
    session.delay = lambda: 0
    initial = session.store.saves()
    count = len(initial)
    click(a, "加载存档")
    click(a, "载入")
    a.wait_for_selector(".scene canvas")
    assert session.entered.wait(2)
    try:
        click(a, "保存游戏")
        a.wait_for_selector(".toast:has-text('等待 AI 行动后保存')")
        click(a, "游戏设置")
        a.wait_for_selector("article.settings")
        assert len(session.store.saves()) == count
    finally:
        session.release.set()
    a.get_by_text("已保存当前牌局", exact=True).wait_for()
    b.wait_for_selector(".moves")
    a.wait_for_function("!document.querySelector('.hud button:disabled')")
    assert a.locator("article.settings").is_visible()
    updated = session.store.saves()
    assert session.calls == 1 and len(updated) == count
    assert updated[0]["id"] == initial[0]["id"]
    assert updated[0]["stamp"] > initial[0]["stamp"]
    assert len(session.game.events) == 3 and session.game.events[-1][2] == "Call"
    assert session.game.actor == 0
    saved, _ = session.store.load(updated[0]["id"])
    assert saved.events == session.game.events
    assert a.evaluate("syncQA.commands.filter(x => x === 'save').length") == 1
    a.locator(".settings h2 button").click()
    # The exit prompt in A is scoped to the exact player decision it observed.
    a.locator(".hud").get_by_role("button", name="回到主菜单").click()
    a.wait_for_selector("article.exit")
    session.delay = lambda: 60
    b.locator(".moves button.mint").click()
    assert session.game is not None
    a.wait_for_function("syncQA.frames.at(-1).cues.includes('act')")
    assert session.game.events[-1][2] == "Check"
    click(a, "确认离开")
    a.wait_for_selector(".toast:has-text('牌局已更新')")
    assert session.game and a.locator(".scene").is_visible()
    exit_game(a)
    menu(a, b)
    print("Save during one mocked model call preserves the new settings dialog.")


def queued_autosave(a, b, session):
    click(a, "游戏设置")

    def tab(name):
        a.get_by_role("tab", name=name).click()

    tab("存档")
    auto = a.get_by_role("switch", name="自动保存")
    auto.click()
    a.locator('.save-options[aria-busy="false"] [aria-checked="false"]').wait_for()
    assert not session.autosave
    tab("效果")
    hold(a, "effects")
    a.get_by_role("switch", name="CRT 滤镜").click()
    a.wait_for_function("!!syncQA.resume")
    tab("存档")
    auto.click()
    a.locator('.save-options[aria-busy="true"] [aria-checked="true"]').wait_for()
    a.keyboard.press("Escape")
    click(a, "新游戏")
    a.get_by_text("正在同步存档设置…").wait_for()
    start = a.get_by_role("button", name="开始游戏")
    assert start.is_disabled() and not session.autosave
    release(a)
    a.locator(".new-game .gold:enabled").wait_for()
    assert not a.locator(".new-game .buttons small").count()
    assert "自动保存" not in a.locator(".new-game").inner_text()
    assert start.is_enabled() and session.autosave
    a.keyboard.press("Escape")
    menu(a, b)
    print("Pending save preference blocks a premature start.")


def checkpoint_race():
    with browser_game(delay=lambda: 60) as (session, browser, url):
        store = session.store
        key = store.save(
            Game(dict(small=100, stack=20000, bots=["normal"], interval=1), 1), False
        )
        a, b = (browser.new_page() for _ in range(2))
        for page in (a, b):
            page.set_default_timeout(7000)
            page.add_init_script("(" + WIRE + ")()")
            page.goto(url)
        menu(a, b)
        click(a, "加载存档")
        click(a, "载入")
        a.locator(".moves").wait_for()
        hold(a, "save")
        click(a, "保存游戏")
        a.wait_for_function("!!syncQA.resume")
        b.locator(".moves .red").first.click()
        b.get_by_role("button", name="下一手").wait_for()
        release(a)
        a.get_by_role("button", name="下一手", disabled=False).wait_for()
        assert not a.get_by_text("已保存当前牌局").count()

        # The next-hand HTTP response describes a save in hand 1. A newer
        # same-version WS checkpoint in hand 2 must not regress on arrival.
        hold(a, "next")
        click(a, "下一手")
        a.wait_for_function("!!syncQA.resume")
        b.get_by_text("#2", exact=True).wait_for()
        click(b, "保存游戏")
        saved = a.get_by_title("保存游戏 · 上次保存于第 2 手")
        saved.wait_for()
        release(a)
        a.get_by_role("button", name="保存游戏", disabled=False).wait_for()
        assert saved.is_visible() and store.load(key)[0].hand == 2
        assert session.state()["saved_current"]
        print("Checkpoints survive late save and next-hand acknowledgements.")


def run():
    with browser_game(PausedModel) as (session, browser, url):
        errors = []
        a, b = (
            browser.new_page(viewport={"width": 1366, "height": 768}) for _ in range(2)
        )
        for page in (a, b):
            page.set_default_timeout(8000)
            page.add_init_script("(" + MONITOR + ")();(" + WIRE + ")()")
            page.on("pageerror", lambda err: errors.append(str(err)))
            page.goto(url)
            page.wait_for_function("syncQA.frames.length > 0")
        menu(a, b)
        tables(a, b, session)
        old_dialog_and_response(a, b, session)
        effect_race(a, b, session)
        queued_autosave(a, b, session)
        pending_save(a, b, session)
        assert not errors, errors
    checkpoint_race()


if __name__ == "__main__":
    run()
