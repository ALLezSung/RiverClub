"""Render worst-case public views at all target desktop sizes."""

import sys

from backend.poker.agents.equity import revealed_equity
from backend.poker.engine import Game
from backend.poker.engine.public import table_view
from backend.poker.session import Session

from .edge import browser_game
from .scenarios import royal_table
from .workspace import QA, SIZES


class Sample(Session):
    n = 8
    phase = "stress"

    def __init__(self, store):
        super().__init__(store)
        store.effects(dict(ink="four"))

    def seat_info(self, index, epoch, hidden=False):
        assert epoch == self.epoch and 0 < index < self.n
        if hidden:
            return dict(mode="hard", style="tag")
        return dict(
            chips=100000000 + index,
            depth=(100000000 + index) / 200,
            win_rate=0.5,
            average=0.5,
        )

    def state(self):
        state = super().state()
        if self.phase != "stress":
            g = royal_table(self.n)
            g.act("allin")
            while not g.done:
                g.act("call")
            assert len(g.pots) == self.n - 1 and all(s.won for s in g.seats)
            v = table_view(g, 2 if self.phase == "allin" else None)
            if v["runout"]:
                v["equity"] = revealed_equity(v)
            return {**state, "game": v}
        g = Game(
            dict(
                small=100,
                stack=100_000_000,
                interval=20,
                bots=["normal"] * (self.n - 1),
            ),
            27,
        )
        g.actor = 0
        v = g.view()
        v.update(
            board=["Ts", "Ah", "Jc", "Qh", "Ks"],
            pot=234567890,
            bb=1,
            sb=0,
            dealer=self.n - 1 if self.n > 2 else 0,
            top=24691356,
            street=3,
            pots=[dict(amount=n, winners=[]) for n in [130456789, 92345678, 11765423]],
            legal=dict(
                fold=True,
                check=False,
                call=12345678,
                minimum=37037034,
                maximum=112345678,
                allin=True,
            ),
        )
        for i, s in enumerate(v["seats"]):
            s.update(
                chips=100000000 + i,
                bet=24691356 if i else 12345678,
                action="Raise",
                hole=["Td", "Ac"] if not i else [],
            )
        return {**state, "game": v}


MEASURE = """() => {
const $=s=>Array.from(document.querySelectorAll(s))
const items=$('.seat,.slots,.wager,.pools,.table .hole,.street,.bar,.hud,.status,.tablelegend')
const issues=[]
const protectedItems=$('.hud,.pools,.slots,.wager,.street,.status,.bar,.info,.chips-stack')
for(const card of $('.shown img,.hole img,.pos')){
    const r=card.getBoundingClientRect()
    if(r.top<0||r.bottom>innerHeight+1||r.left<0||r.right>innerWidth+1)issues.push('edge '+card.className)
    for(const b of protectedItems){
        const t=b.getBoundingClientRect()
        const w=Math.min(t.right,r.right)-Math.max(t.left,r.left)
        const h=Math.min(t.bottom,r.bottom)-Math.max(t.top,r.top)
        if (w>1 && h>1) issues.push(['covered',card.className,b.className,Math.round(w),Math.round(h)])
    }
}
function name(el){return el.className+' '+(el.dataset.seat||el.dataset.bet||'')}
for(const [i,a] of items.entries()){
    const r=a.getBoundingClientRect()
    if(r.left < -1 || r.right>innerWidth+1 || r.top < -1 || r.bottom>innerHeight+1)issues.push('overflow '+name(a))
    for (const b of items.slice(i+1)){
        const t=b.getBoundingClientRect()
        const w=Math.min(t.right,r.right)-Math.max(t.left,r.left)
        const h=Math.min(t.bottom,r.bottom)-Math.max(t.top,r.top)
        if (w>1 && h>1) issues.push([name(a),name(b),Math.round(w),Math.round(h)])
    }
}
for(const el of $('.info,.bar button,.bar input,.hud button,.log')){
  const r=el.getBoundingClientRect()
  if(el.disabled||r.width===0)continue
  if(!el.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)))issues.push('hit '+name(el))
}
for(const el of $('.identity b,.act,.pot b,.wager b,.bar button,.result,.metric b')){
 if(el.scrollWidth>el.clientWidth+2&&el.clientWidth)issues.push('clipped '+name(el))
}
return issues
}"""


# Test the actual lifted image, not just its unchanged layout box. This also
# checks that the bottom edge of the original slot still holds the hover.
BOARD = """slot => {
  const r = e=>e.getBoundingClientRect();
  const image = slot.querySelector('img');
  const card = r(image), home = r(slot);
  const all = s=>Array.from(document.querySelectorAll(s));
  const error = [];
  if(card.width<home.width*1.1 || card.top>=home.top || !slot.matches(':hover') ||
     !slot.contains(document.elementFromPoint(home.x+home.width/2, home.bottom-1)))
     error.push('hover target');
  for(const el of all('.slots i,.pools,.street,.wager,.seat,.tablelegend,.chips')){
    if(el===slot) continue;
    const b=r(el);
    const x=Math.min(card.right,b.right)-Math.max(card.left,b.left);
    const y=Math.min(card.bottom,b.bottom)-Math.max(card.top,b.top);
    if(x>0.25 && y>0.25)error.push([el.className,x,y])
  }
  return {error, pot:card.top-r(document.querySelector('.pools')).bottom,
    street:r(document.querySelector('.street')).top-card.bottom};
}"""


def inspect_board(page, full):
    slots = page.locator(".slots i.filled")
    count = slots.count()
    assert count in (4, 5)
    for j in range(count) if full else [count // 2]:
        cell = slots.nth(j)
        cell.hover()
        cell.evaluate(
            "s=>Promise.all(s.querySelector('img').getAnimations().map(a=>a.finished))"
        )
        yield j, cell.evaluate(BOARD)
    page.mouse.move(4, 4)
    page.wait_for_function(
        """() => [...document.querySelectorAll('.slots img')].every(
            e => Math.abs(e.getBoundingClientRect().width-e.parentNode.getBoundingClientRect().width)<.1)"""
    )


MODAL = """() => {
  const modal = document.querySelector('article');
  if(!modal)return ['missing dialog'];
  const result=[];
  for(const item of [modal,...modal.querySelectorAll("button,select")]){
    const r=item.getBoundingClientRect()
    if(r.top < 0 || r.bottom>innerHeight+1 || r.left<0 || r.right>innerWidth+1) result.push(['dialog overflow',item.className]);
    if(!item.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)))result.push(['blocked',item.className])
  }
  return result;
}"""


def run(quick=False):
    with browser_game(Sample) as (session, browser, url):
        page = browser.new_page(viewport={"width": 1280, "height": 720})
        page.set_default_timeout(8000)
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        checks = 0
        dialogs = 0
        clearance = []

        def measure(which, js=MEASURE):
            if issues := page.evaluate(js):
                errors.append((n, w, phase, which, issues))

        def snap(title):
            page.screenshot(path=QA / f"{title}-{n}-{w}.png", animations="disabled")

        for n in [8] if quick else range(2, 9):
            print(f"Checking {n} seats", flush=True)
            session.n = n
            for phase in ["stress", "allin", "royal"]:
                session.phase = phase
                page.goto(url)
                page.wait_for_selector(".scene canvas")
                page.evaluate("document.fonts.ready")
                assert page.locator(".seat").count() == n, (n, phase, errors)
                for w, h in SIZES[:1] if quick else SIZES:
                    page.set_viewport_size(dict(width=w, height=h))
                    page.mouse.move(4, 4)
                    page.wait_for_timeout(100)
                    measure("base")
                    checks += 1
                    if n == 8 or (w == 1280 and phase == "stress"):
                        snap(phase)
                    if n == 8 or w == 1280:
                        for card, result in inspect_board(page, n == 8):
                            if result["error"]:
                                errors.append((n, w, phase, card, result["error"]))
                            clearance.append([result["pot"], result["street"]])
                    if n != 8:
                        continue
                    for card in range(2):
                        page.locator(".hole img").nth(card).hover()
                        page.wait_for_timeout(183)
                        measure("hover" + str(card))
                    page.mouse.move(4, 4)
                    if phase != "stress":
                        hands = page.locator(".backs.shown")
                        assert hands.count() == n - 1
                        for seat in range(n - 1):
                            hands.nth(seat).hover()
                            assert hands.nth(seat).evaluate("el=>el.matches(':hover')")
                            measure(f"opponent hover {seat + 1}")
                        page.mouse.move(4, 4)
                        continue
                    shove = page.locator(".bar .all")
                    box = shove.bounding_box()
                    shove.click()
                    assert shove.get_attribute("aria-label") == "确认全下"
                    assert not page.locator(".shade").count()
                    assert shove.bounding_box() == box
                    measure("confirm")
                    page.keyboard.press("Escape")
                    page.locator(".log").click()
                    page.get_by_role("dialog", name="行动记录").wait_for()
                    measure("history", MODAL)
                    page.keyboard.press("Escape")
                    page.locator(".info").nth(3).click()
                    page.wait_for_selector('.stats-list[aria-busy="false"]')
                    page.get_by_text("显示隐藏信息").click()
                    page.wait_for_selector(".revealed")
                    page.wait_for_timeout(200)
                    measure("inspector", MODAL)
                    page.get_by_label("关闭详情").click()
                    original = page.locator(".slots img").first.get_attribute("src")
                    for ink in ("classic", "four"):
                        page.get_by_label("游戏设置").click()
                        page.get_by_label("扑克牌配色").select_option(ink)
                        page.wait_for_timeout(210)
                        measure("preferences", MODAL)
                        page.locator(".settings h2 button").click()
                        current = page.locator(".slots img").first.get_attribute("src")
                        assert (original == current) == (ink == "four")
                        measure("ink " + ink)
                        if w == 1280 and ink == "classic":
                            snap(ink)
                    dialogs += 4
        print(
            "layout checks",
            checks,
            "dialogs",
            dialogs,
            "issues",
            len(errors),
            flush=True,
        )
        print(
            "board hovers",
            len(clearance),
            "min pot/street gap (px)",
            [round(min(group), 2) for group in zip(*clearance)],
        )
        assert not errors, errors[:12]


if __name__ == "__main__":
    run("quick" in sys.argv)
