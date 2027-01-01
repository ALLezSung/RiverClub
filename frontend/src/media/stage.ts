import type { Game } from "../types";
import { fmt } from "../types";
import { Clock } from "./clock";
import { breakdown, paintChips } from "../table/chipArt";
import { seatPoint, wager } from "../table/Surface";
import { cardUrl, Ink } from "../table/deck";
import { mixer } from "./mixer";

export type Point = number[];
export const deck = [22.7, 49.5];
const ease = (p: number) => 1 - (1 - p) ** 2;
// Short acceleration and braking ramps keep the longest deals from
// covering a large fraction of the table in their first two frames.
function travel(p: number): number {
  const ramp = 0.18;
  if (p > 1 - ramp) return 1 - travel(1 - p);
  return (p < ramp ? (p * p) / (2 * ramp) : p - ramp / 2) / (1 - ramp);
}
function path(frame: (p: number) => Keyframe) {
  // Control points, not rendered frames. The display sets the cadence.
  return Array.from({ length: 25 }, (_, index) => frame(index / 24));
}
function center(table: DOMRect, el: Element): Point {
  const r = el.getBoundingClientRect();
  return [
    (100 * (r.x + r.width / 2 - table.x)) / table.width,
    (100 * (r.y + r.height / 2 - table.y)) / table.height,
  ];
}

// The final action can also collect the street. The previous DOM is
// already gone by then, so keep its chip centres in table coordinates.
export function measureBets(rail: HTMLElement) {
  const bets = new Map<number, Point>();
  const table = rail.parentElement!;
  const bounds = table.getBoundingClientRect();
  if (bounds.width && bounds.height)
    table.querySelectorAll<HTMLElement>("[data-bet]").forEach((el) => {
      const chips = el.querySelector(".chips-bet");
      if (chips) bets.set(Number(el.dataset.bet), center(bounds, chips));
    });
  return bets;
}

type Flight = {
  scale?: number;
  fromScale?: number;
  angle?: number;
  fade?: boolean;
  turn?: boolean;
};
function pin(el: HTMLElement, [x, y]: Point) {
  el.style.left = x + "%";
  el.style.top = y + "%";
}

// Every ephemeral node belongs to this batch. The rail uses exactly the
// same coordinate system as the table, including after a window resize.
export class Stage {
  readonly clock = new Clock();
  private counters = new Map<number, HTMLSpanElement>();
  private destinations = new Map<string, Point>();
  readonly table: HTMLElement;
  constructor(
    readonly rail: HTMLDivElement,
    readonly g: Game,
    readonly ink: Ink,
    private readonly decor: boolean,
    private readonly bets: Map<number, Point>,
  ) {
    this.table = rail.parentElement!;
  }
  query(selector: string) {
    return this.table.querySelector<HTMLElement>(selector);
  }
  seat(i: number) {
    return seatPoint(this.g.seats.length, i);
  }
  // Compact pots put the chips beside the label. Measure each destination
  // once per batch and keep all positions in table coordinates.
  point(selector: string, fallback: Point) {
    const saved = this.destinations.get(selector);
    if (saved) return saved;
    const el = this.query(selector);
    let point = fallback;
    if (el) {
      const t = this.table.getBoundingClientRect();
      if (t.width && t.height) point = center(t, el);
    }
    this.destinations.set(selector, point);
    return point;
  }
  bet(i: number) {
    const saved = this.bets.get(i);
    if (saved) return saved;
    const {
      point: [x, y],
      edge,
    } = wager(this.g.seats.length, i);
    return [x + (edge === "left" ? 1.15 : edge === "right" ? -1.15 : 0), y];
  }
  stack(i: number) {
    const [x, y] = this.seat(i);
    // An all-in winner has no stack on screen before the first award.
    return this.point(`[data-seat="${i}"] .chips-stack`, [x + 7.25, y - 10]);
  }
  pool(i: number) {
    return this.point(`[data-pool="${i}"] .chips-pot`, [50, 25.75]);
  }
  sound(t: number, ...args: Parameters<typeof mixer.hit>) {
    this.clock.sound(t, () => mixer.hit(...args));
  }
  tween(
    el: HTMLElement | null,
    start: number,
    duration: number,
    transform: (p: number) => string,
    channel: "core" | "decor" | "shake" = "core",
  ) {
    if (!el) return;
    this.clock.span(
      start,
      duration,
      (p) => (el.style.transform = transform(p)),
      () => el.style.removeProperty("transform"),
      channel,
    );
  }
  sprite(
    el: HTMLElement,
    from: Point,
    to: Point,
    start: number,
    duration: number,
    lift: number,
    roll: number,
    {
      scale = 1,
      fromScale = 1,
      angle = 0,
      fade = false,
      turn = false,
    }: Flight = {},
  ) {
    el.style.opacity = "0";
    pin(el, from);
    this.rail.append(el);
    const [dx, dy] = [to[0] - from[0], ((to[1] - from[1]) * 536) / 1240];
    this.clock.animate(
      el,
      start,
      duration,
      path((p) => {
        const k = travel(p);
        const y = dy * k - lift * 4 * k * (1 - k);
        const rotation = roll + (angle - roll) * k;
        const size = fromScale + (scale - fromScale) * k;
        // A face-up card takes over edge-on, without a full-width flash.
        const width = turn ? Math.cos(Math.max(0, p - 0.75) * 2 * Math.PI) : 1;
        return {
          transform: `translate3d(${dx * k}cqw, ${y}cqw, 0) rotate(${rotation}deg) scale(${width * size}, ${size})`,
          opacity: fade ? 1 - p * p : 1,
        };
      }),
      () => el.remove(),
    );
  }
  card(
    from: Point,
    to: Point,
    t: number,
    ms = 215,
    scale = 1,
    code = "",
    fade = false,
    roll = -28,
    landing: Pick<Flight, "angle" | "turn"> = {},
  ) {
    const el = new Image();
    el.src = cardUrl(code, this.ink);
    el.className = "flight playing-card";
    this.sprite(el, from, to, t, ms, 2.25, roll, { scale, fade, ...landing });
    return el;
  }
  coins(
    from: Point,
    to: Point,
    amount: number,
    t: number,
    ms: number,
    bet?: "from" | "to",
  ) {
    if (!amount) return;
    const c = document.createElement("canvas");
    c.className = "flying-chips";
    paintChips(c, breakdown(amount));
    // Wide piles already hit the width limit in both states.
    const limit = (4.7 * c.height) / c.width;
    const small = Math.min(1.86, limit) / Math.min(2.9, limit);
    this.sprite(c, from, to, t, ms, 0.62, 18, {
      fromScale: bet === "from" ? small : 1,
      scale: bet === "to" ? small : 1,
    });
  }
  post(i: number, amount: number, t: number, ms: number) {
    this.coins(this.seat(i), this.bet(i), amount, t, ms, "to");
    this.clock.mask(this.query(`[data-bet="${i}"]`), t + ms);
  }
  banner(msg: string, t: number, ms: number, style = "") {
    const el = document.createElement("div");
    el.className = "cue-label " + style;
    el.textContent = msg;
    el.hidden = true;
    this.rail.append(el);
    this.clock.span(
      t,
      ms,
      (p) => {
        el.hidden = false;
        el.style.transform =
          "translateY(" + (1 - ease(Math.min(1, p * 4))) + "cqw)";
        el.style.opacity = String(Math.min(1, p * 7, (1 - p) * 8));
      },
      () => el.remove(),
    );
  }
  impact(t: number) {
    this.tween(
      this.table,
      t,
      210,
      (p) =>
        "translate(" +
        Math.sin(30 * p) * (1 - p) * 0.38 +
        "cqw," +
        Math.sin(43 * p) * (1 - p) * 0.19 +
        "cqw)",
      "shake",
    );
  }
  burst(point: Point, t: number, count: number) {
    if (!this.decor) return;
    for (let k = 0; k < count; k++) {
      const a = (2 * Math.PI * k) / count;
      const el = document.createElement("i");
      el.className = "confetti";
      el.style.backgroundColor = ["#ffda65", "#74edbd", "#fa8294", "#fef5d3"][
        k % 4
      ];
      pin(el, point);
      el.hidden = true;
      this.rail.append(el);
      this.clock.span(
        t,
        520 + (k % 4) * 60,
        (p) => {
          el.hidden = false;
          const r = (2 + (k % 5)) * ease(p);
          el.style.transform =
            "translate(" +
            Math.cos(a) * r +
            "cqw," +
            (Math.sin(a) * r - 3 * p + 6 * p * p) +
            "cqw) rotate(" +
            p * (280 + k * 28) +
            "deg)";
          el.style.opacity = String(1 - p * p);
        },
        () => el.remove(),
        "decor",
      );
    }
  }
  count(i: number, from: number, amount: number, t: number, landing?: number) {
    const b = this.query('[data-seat="' + i + '"] .identity b');
    if (!b) return;
    // During a showdown even the presence of a counter would identify a
    // future winner. Install it at that seat's first public award only.
    const begin = () => {
      if (this.counters.has(i)) return;
      const overlay = document.createElement("span");
      overlay.className = "counter";
      overlay.textContent = fmt(from);
      b.style.visibility = "hidden";
      b.parentElement?.append(overlay);
      this.counters.set(i, overlay);
      this.clock.onStop(() => {
        b.style.removeProperty("visibility");
        overlay.remove();
        this.counters.delete(i);
      });
    };
    if (this.g.show) this.clock.span(t, 0, begin);
    else begin();
    this.clock.span(
      landing ?? t + 271,
      landing === undefined ? 360 : 235,
      (p) => {
        const el = this.counters.get(i);
        if (el) el.textContent = fmt(from + Math.round(amount * ease(p)));
      },
    );
  }
  flip(el: HTMLElement | null, t: number, ms: number, angle = 0) {
    if (!el) return;
    this.clock.mask(el, t);
    this.clock.animate(
      el,
      t,
      ms,
      path((p) => ({
        transform: `rotate(${angle}deg) perspective(28cqw) rotateY(${90 * (1 - ease(p))}deg) translateY(${-0.72 * Math.sin(p * Math.PI)}cqw)`,
      })),
    );
    this.sound(t, "flip", 0.47);
  }
}
