import type { Game } from "../types";
import { fmt } from "../types";
import { Clock } from "./clock";
import { breakdown, token } from "../table/Chips";
import { seatPoint } from "../table/Surface";
import { cardUrl, Ink } from "../table/deck";
import { mixer } from "./mixer";

export type Point = number[];
export const deck = [22.7, 49.5];
const ease = (p: number) => 1 - (1 - p) ** 2;
function pin(el: HTMLElement, [x, y]: Point) {
  el.style.left = x + "%";
  el.style.top = y + "%";
}

// Every ephemeral node belongs to this batch. The rail uses exactly the
// same coordinate system as the table, including after a window resize.
export class Stage {
  readonly clock = new Clock();
  private counters = new Map<number, HTMLSpanElement>();
  private destinations = new Map<number, Point>();
  readonly table: HTMLElement;
  constructor(
    readonly rail: HTMLDivElement,
    readonly g: Game,
    readonly ink: Ink,
    private readonly decor: boolean,
  ) {
    this.table = rail.parentElement!;
  }
  query(selector: string) {
    return this.table.querySelector<HTMLElement>(selector);
  }
  seat(i: number) {
    return seatPoint(this.g.seats.length, i);
  }
  stack(i: number) {
    const [x, y] = this.seat(i);
    return [x + 7.25, y - 7.2];
  }
  pool(i: number) {
    const saved = this.destinations.get(i);
    if (saved) return saved;
    const el = this.query('[data-pool="' + i + '"]');
    if (!el) return [50, 26];
    const r = el.getBoundingClientRect(),
      t = this.table.getBoundingClientRect();
    const point = [(100 * (r.x + r.width / 2 - t.x)) / t.width, 26];
    this.destinations.set(i, point);
    return point;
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
    scale = 1,
    fade = false,
  ) {
    el.style.visibility = "hidden";
    pin(el, from);
    this.rail.append(el);
    const [dx, dy] = [to[0] - from[0], ((to[1] - from[1]) * 536) / 1240];
    this.clock.span(
      start,
      duration,
      (p) => {
        const k = ease(p),
          arch = 4 * p * (1 - p);
        el.style.visibility = "visible";
        el.style.transform =
          "translate(" +
          dx * k +
          "cqw," +
          (dy * k - lift * arch) +
          "cqw) rotate(" +
          roll * (1 - p) +
          "deg) scale(" +
          (1 + (scale - 1) * k) +
          ")";
        if (fade) el.style.opacity = String(1 - p * p);
      },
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
  ) {
    const el = new Image();
    el.src = cardUrl(code, this.ink);
    el.className = "flight playing-card";
    this.sprite(el, from, to, t, ms, 2.25, roll, scale, fade);
    return el;
  }
  coins(from: Point, to: Point, amount: number, t: number, ms = 280) {
    if (!amount) return;
    const first = breakdown(amount)[0];
    const c = document.createElement("canvas");
    c.width = 48;
    c.height = 56;
    c.className = "flying-chips";
    const ctx = c.getContext("2d")!;
    for (let j = 0; j < Math.min(first.count, 5); j++)
      ctx.drawImage(token(first.value), 0, 24 - j * 6);
    this.sprite(c, from, to, t, ms, 0.62, 18);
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
  count(i: number, from: number, amount: number, t: number) {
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
    this.clock.span(t + 271, 360, (p) => {
      const el = this.counters.get(i);
      if (el) el.textContent = fmt(from + Math.round(amount * ease(p)));
    });
  }
  flip(el: HTMLElement | null, t: number, ms: number) {
    if (!el) return;
    this.clock.mask(el, t);
    this.tween(
      el,
      t,
      ms,
      (p) =>
        "perspective(28cqw) rotateY(" +
        (1 - ease(p)) * 90 +
        "deg) translateY(" +
        -0.72 * Math.sin(p * Math.PI) +
        "cqw)",
    );
    this.sound(t, "flip", 0.47);
  }
}
