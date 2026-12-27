"""Inspect the rendered chip faces, exact tooltips and crowded table layouts."""

from .edge import browser_game
from .visual_qa import MEASURE, Sample, inspect_board
from .workspace import SIZES

VALUES = (1_000_000, 100_000, 25_000, 5_000, 1_000, 500, 100, 25, 5, 1)


class ChipTable(Sample):
    def state(self):
        state = super().state()
        game = state["game"]
        # Synthetic public views, including simultaneous 9-digit wagers, 7
        # pots, and all ten denominations in every stack. No engine mutations.
        amount = (
            1,
            20_000,
            100_000_000,
            12_345_678,
            25_999_999,
            99_999_999,
            799_999_999,
        )[self.n - 2]
        game["pots"] = [dict(amount=amount, winners=[]) for _ in range(self.n - 1)]
        game.update(pot=amount * (self.n - 1), top=amount)
        if self.n >= 7:
            game.update(dealer=self.n - 2, sb=2)
        game["legal"].update(
            check=True, fold=False, call=0, minimum=amount + 1, maximum=2 * amount
        )
        for s in game["seats"]:
            s.update(chips=amount, bet=amount)
        return state


# Capture the actual cached tiles inserted into each canvas. Checking only
# titles would miss a clipped denomination or a display:none in compact pots.
TRACK = """() => {
  const draw = CanvasRenderingContext2D.prototype.drawImage;
  window.chipCalls = new WeakMap();
  window.flights = [];
  CanvasRenderingContext2D.prototype.drawImage = function(...args) {
    if (this.canvas.matches('.chips,.flying-chips')) {
      const calls = chipCalls.get(this.canvas) || [];
      if (!calls.length && this.canvas.matches('.flying-chips')) flights.push(calls);
      calls.push(args);
      chipCalls.set(this.canvas, calls);
    }
    return draw.apply(this,args);
  };
}"""

FACES = """() => Array.from(document.querySelectorAll('.chips'), c=>{
  const calls = chipCalls.get(c) || [];
  const caps = new Map(calls.map(([tile,x,y])=>[tile,[x,y]]));
  const patch = (img,x,y)=>img.getContext('2d').getImageData(x+12,y+3,24,14).data;
  let visible = 0;
  for (const [tile,[x,y]] of caps) {
    const front = patch(c,x,y);
    if (patch(tile,0,0).every((v,i)=>v===front[i])) visible++;
  }
  return [c.parentElement.querySelector('b').textContent,c.title,visible,calls.length];
})"""

LAYOUT = """() => {
  const issues=[], rect=el=>el.getBoundingClientRect();
  const obstacles=document.querySelectorAll('.backs,.hud,.bar,.info,.slots,.pos,.seat,.wager,.act,.pot b,.pot small,.wager b');
  for (const el of document.querySelectorAll('.chips')) {
    const r=rect(el);
    if (r.width<1 || r.height<1 || document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)!==el)
      issues.push(['hidden',el.className]);
    for (const obstacle of obstacles) {
      if (obstacle.contains(el)) continue;
      const b=rect(obstacle);
      if (Math.min(b.right,r.right)-Math.max(b.left,r.left)>0.25 &&
          Math.min(b.bottom,r.bottom)-Math.max(b.top,r.top)>0.25)
        issues.push([el.className,obstacle.className]);
    }
  }
  return issues;
}"""


def check_faces(page, n):
    faces = page.evaluate(FACES)
    assert len(faces) == 3 * n - 1
    for total, title, visible, draws in faces:
        amount = int(total.replace(",", ""))
        stacks = []
        for value in VALUES:
            count, amount = divmod(amount, value)
            if count:
                stacks.append((value, count))
        assert title == "，".join(f"{value:,} × {count}" for value, count in stacks)
        assert visible == len(stacks), (title, visible)
        expected = sum(c for _, c in stacks)
        if stacks[0][1] <= 25 or len(stacks) == 1:
            assert draws == expected, (title, draws)
        assert len(stacks) <= draws <= min(expected, 136), (title, draws)
    return faces


def run():
    with browser_game(ChipTable) as (session, browser, url):
        page = browser.new_page()
        page.add_init_script(f"({TRACK})()")
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        for n in range(2, 9):
            session.n = n
            page.goto(url)
            page.wait_for_selector(".scene canvas")
            page.evaluate("document.fonts.ready")
            faces = check_faces(page, n)
            for w, h in SIZES:
                page.set_viewport_size(dict(width=w, height=h))
                issues = page.evaluate(MEASURE) + page.evaluate(LAYOUT)
                assert not issues, (n, w, issues)
                if n == 8:
                    for j, result in inspect_board(page, True):
                        assert not result["error"], (w, j, result)
            assert page.evaluate(FACES) == faces, "unchanged stacks repainted"
        assert not errors, errors
        print(
            "chip layouts",
            7 * len(SIZES),
            "board hovers",
            5 * len(SIZES),
            "visible at full table",
            sum(f[2] for f in faces),
        )


if __name__ == "__main__":
    run()
