import { Cue, Game, fmt } from "../types";
import { Stage, deck } from "./stage";

type Kind<T> = Extract<Cue, { kind: T }>;
export type Payout = Kind<"award"> & { phase: "flight" | "landed" | "done" };
type Highlight = (payout: Payout) => void;
// Payout and return labels share one line with the all-in announcement.
const allInMs = 514;

function allIn(s: Stage, seats: number[], t: number, level = "") {
  s.sound(t + 65, "thud", 0.95, 0.73);
  s.impact(t + 184);
  const names = seats.map((i) => s.g.seats[i].name).join(" / ");
  const caption = (level ? level + "   ·   " : "") + "ALL IN   ·   " + names;
  s.banner(caption, t, level ? 940 : allInMs, "all-in");
}

function deal(s: Stage, c: Kind<"deal">, old?: Game) {
  const n = s.g.seats.length;
  const base = old ? 300 : 0;
  if (old) {
    old.board.forEach((card, i) =>
      s.card([33.4 + i * 8.3, 49.5], deck, 12 * i, 255, 0.8, card, true),
    );
    old.seats[0].hole.forEach((card, i) =>
      s.card([65 + 8 * i, 91], deck, 0, 280, 1, card, true),
    );
    s.sound(0, "sweep", 0.44);
    const d = document.createElement("div");
    d.className = "pos flying-button";
    d.textContent = "D";
    s.sprite(d, s.seat(old.dealer), s.seat(c.dealer), base, 300, 1.6, 120);
    s.clock.mask(s.query('[data-seat="' + c.dealer + '"] .pos'), base + 300);
  } else {
    for (let i = 0; i < n; i++) {
      const seat = s.query('[data-seat="' + i + '"]');
      s.clock.mask(seat, 30 * i);
      s.tween(
        seat,
        30 * i,
        220,
        (p) => "translateY(" + (1 - p) ** 2 * 2 + "cqw)",
      );
    }
    s.tween(
      s.query(".scene"),
      0,
      260,
      (p) => "scale(" + (0.96 + p * 0.04) + ")",
    );
  }
  const level = c.level_up
    ? "升盲  " + fmt(s.g.small) + " / " + fmt(s.g.big)
    : "";
  if (level) s.sound(60, "spark", 0.54, 1.2);
  const forced: number[] = [];
  let lastShove = 0;
  for (const [k, [, i, move, amount]] of c.blinds.entries()) {
    const t = base + 225 + k * 80;
    s.post(i, amount, t, 340);
    s.sound(t + 280, "chip", 0.47);
    if (move === "All in") {
      forced.push(i);
      lastShove = t;
    }
  }
  // Blind posts have no separate act cue. Share one hit and caption even
  // if both blinds run out of chips on the same level change.
  if (forced.length) allIn(s, forced, lastShove, level);
  else if (level) s.banner(level, 80, 940, "level");
  s.sound(base + 230, "shuffle", 0.45, 1.37);
  for (let j = 0; j < 4; j++)
    s.card(
      deck,
      [22.7 + (j % 2 ? 1 : -1) * 1.8, 49],
      base + 230 + j * 58,
      250,
      1,
      "",
      true,
      j % 2 ? 24 : -20,
    );
  // Start travelling as the shuffle finishes. Keep the original arrival
  // spacing, reveal times and delay before the first action.
  const firstArrival = base + 950;
  const flight = 295;
  for (const [j, i] of [...c.order, ...c.order].entries()) {
    const k = Number(j >= c.order.length);
    const arrival = firstArrival + j * 74;
    const t = arrival - flight;
    const [x, y] = s.seat(i);
    const selector =
      (i ? '[data-seat="' + i + '"] .backs' : ".hole") +
      " img:nth-child(" +
      (k + 1) +
      ")";
    const el = s.query(selector);
    const dest = s.point(
      selector,
      i ? [x + (k ? 1.05 : -1.05), y - 11.4] : [65 + k * 8, 91],
    );
    const angle = i ? (k ? 9 : -8) : k ? 6 : -6;
    s.card(
      deck,
      dest,
      t,
      flight,
      (i ? 2.35 : 8.75) / 4.84,
      "",
      false,
      k ? 26 : -28,
      { angle, turn: !i },
    );
    s.sound(t, "slide", 0.34, 1.12);
    if (!i) s.flip(el, arrival, 282, angle);
    else if (!el?.closest(".shown")) s.clock.mask(el, arrival);
  }
  return firstArrival + (2 * c.order.length - 1) * 74 + 280;
}

function action(s: Stage, c: Kind<"act">, t: number) {
  const { seat: i, move } = c;
  const el = s.query('[data-seat="' + i + '"]');
  const from = s.seat(i);
  if (move === "Check") {
    for (const offset of [0, 123]) {
      s.tween(
        el,
        t + offset,
        105,
        (p) => "translateY(" + Math.sin(p * Math.PI) * 0.4 + "cqw)",
      );
      s.sound(t + offset + 32, "click", 0.47, 0.74);
    }
  } else if (move === "Fold") {
    const [x, y] = i ? from : [69, 91];
    for (const k of [-1, 1])
      s.card(
        [x + k * 1.5, y - (i ? 11 : 0)],
        [27, 55],
        t,
        290,
        0.58,
        "",
        true,
        k * 34,
      );
    s.sound(t, "slide", 0.5, 0.68);
  } else {
    s.post(i, c.amount, t, 282);
    s.sound(
      t + 195,
      "chip",
      move === "Call" ? 0.47 : 0.69,
      move === "Call" ? 1.25 : 1,
    );
    if (move === "All in") allIn(s, [i], t);
    else if (c.large) s.sound(t + 210, "thud", 0.72, 1.28);
  }
  return t + (move === "All in" ? allInMs : 296);
}

function grade(label: string) {
  if (label === "皇家同花顺") return 5;
  if (["四条", "同花顺"].includes(label)) return 4;
  if (["同花", "葫芦"].includes(label)) return 3;
  if (["三条", "顺子"].includes(label)) return 2;
  return label ? 1 : 0;
}

function announce(s: Stage, c: Kind<"award">) {
  const name = c.pool ? "边池 " + c.pool : "主池";
  if (c.awards.length <= 2) {
    return (
      name +
      "   ·   " +
      c.awards
        .map((a) => s.g.seats[a.seat].name + " +" + fmt(a.amount))
        .join("  /  ")
    );
  }
  const base = Math.min(...c.awards.map((a) => a.amount));
  const odd = c.awards.filter((a) => a.amount > base).length;
  return (
    name +
    "   ·   " +
    c.awards.length +
    " 人平分  每人 +" +
    fmt(base) +
    (odd ? "  另派 " + odd + " 枚奇数筹码" : "")
  );
}

function payout(
  s: Stage,
  c: Kind<"award">,
  t: number,
  running: number[],
  focus: Highlight,
  celebrated: Set<number>,
) {
  const level = s.g.show ? Math.max(...c.awards.map((a) => grade(a.label))) : 0;
  const accent = !celebrated.has(level);
  celebrated.add(level);
  const source = s.pool(c.pool);
  const active = s.query('[data-pool="' + c.pool + '"]');
  const multiple = s.g.pots.length > 1;
  const launch = t + 85;
  const flight = 360;
  const landing = launch + flight;
  s.clock.span(t, 0, () => focus({ ...c, phase: "flight" }));
  if (multiple)
    s.clock.span(landing, 0, () => focus({ ...c, phase: "landed" }));
  s.tween(
    active,
    t,
    610,
    (p) =>
      "scale(" +
      (1 + (s.g.pots.length > 3 ? 0.035 : 0.12) * Math.sin(Math.PI * p)) +
      ")",
  );
  s.sound(t, "sweep", 0.58);
  const msg = announce(s, c);
  s.banner(
    msg + (level ? "   " + c.awards[0].label : ""),
    t,
    700,
    "grade-" + level,
  );
  for (const a of c.awards) {
    const dest = s.stack(a.seat);
    s.coins(source, dest, a.amount, launch, flight);
    s.count(
      a.seat,
      running[a.seat],
      a.amount,
      t,
      multiple ? landing : undefined,
    );
    running[a.seat] += a.amount;
    if (accent && level >= 2)
      s.burst(
        dest,
        t + 240,
        Math.max(5, Math.ceil((level * 4) / Math.sqrt(c.awards.length))),
      );
  }
  s.sound(multiple ? landing : t + 325, "chip", 0.74, 0.91);
  if (accent && level >= 3)
    s.sound(t + 202, "spark", 0.64, level === 5 ? 0.92 : 1.18);
  else if (c.awards.some((a) => a.seat === 0))
    s.sound(t + 266, "ping", 0.61, 1.19);
  if (accent && level >= 4) {
    s.impact(t + 190);
    s.tween(
      s.query(".slots"),
      t + 32,
      640,
      (p) => "scale(" + (1 + 0.074 * Math.sin(Math.PI * p)) + ")",
      "decor",
    );
  }
  if (accent && level === 5) {
    s.burst([26, 51], t + 40, 22);
    s.burst([74, 51], t + 40, 22);
    s.sound(t + 655, "ping", 0.63, 1.48);
    s.banner("♛   ROYAL FLUSH   ♛", t + 715, 700, "royal");
  }
  const end = t + (accent && level === 5 ? 1415 : 722);
  if (multiple && c.pool === s.g.pots.length - 1)
    s.clock.span(end, 0, () => focus({ ...c, phase: "done" }));
  return end;
}

// Public cues are descriptive only. A skipped, hidden or interrupted batch
// cannot send an action, request any private state or settle a pot.
export function compose(
  s: Stage,
  cues: Cue[],
  old: Game | undefined,
  focus: Highlight,
) {
  let t = 0;
  const celebrated = new Set<number>();
  const stack = s.g.seats.map((v) => v.chips - v.won);
  for (const cue of cues) {
    switch (cue.kind) {
      case "deal":
        t = deal(s, cue, old);
        break;
      case "act":
        t = action(s, cue, t);
        break;
      case "collect": {
        let returned = false;
        cue.refunds.forEach((amount, i) => {
          if (!amount) return;
          returned = true;
          s.coins(s.bet(i), s.stack(i), amount, t, 255, "from");
          s.banner("无人跟注   ·   退回 " + fmt(amount), t, 458, "refund");
        });
        if (returned) {
          s.sound(t, "chip", 0.37);
          t += 262;
        }
        for (const { seat, pool, amount } of cue.transfers) {
          s.coins(
            s.bet(seat),
            s.pool(pool),
            amount,
            t + 12 * pool,
            248,
            "from",
          );
        }
        if (cue.transfers.length) {
          s.sound(t, "sweep", 0.48);
          t += 296;
        }
        break;
      }
      case "street": {
        const flop = cue.street === 1;
        const indices = flop ? [0, 1, 2] : [cue.street + 1];
        for (const [k, i] of indices.entries()) {
          const at = t + k * 142;
          const slot = ".slots i:nth-child(" + (i + 1) + ")";
          const dest = s.point(slot, [33.4 + i * 8.3, 49.5]);
          s.card(deck, dest, at, 215, 7.62 / 4.84, "", false, -28, {
            turn: true,
          });
          s.flip(s.query(slot + " img"), at + 215, 170);
        }
        t += flop ? 685 : 390;
        break;
      }
      case "turn":
        s.sound(t, "ping", 0.52, 1.04);
        break;
      case "open":
        s.sound(t, "spark", 0.42, 1.29);
        for (const el of Array.from(
          s.table.querySelectorAll<HTMLElement>(".shown img"),
        ))
          s.flip(el, t, 287);
        t += 324;
        break;
      case "award":
        t = payout(s, cue, t, stack, focus, celebrated);
        break;
      case "out":
        for (const i of cue.seats)
          s.tween(
            s.query('[data-seat="' + i + '"]'),
            t,
            380,
            (p) => "translateY(" + Math.sin(p * Math.PI) * 0.9 + "cqw)",
          );
        s.sound(t, "thud", 0.56, 0.8);
        s.banner(
          cue.seats.map((i) => s.g.seats[i].name).join(" / ") + "   出局",
          t,
          515,
          "depart",
        );
        t += 520;
        break;
      case "duel":
        s.banner("最终单挑", t, 800, "level");
        s.sound(t, "spark", 0.47, 1.22);
        t += 810;
        break;
      case "champion":
        s.burst([50, 40], t, 42);
        s.banner("♛   冠军   " + s.g.seats[cue.seat].name, t, 1030, "champion");
        s.sound(t, "spark", 0.8, 0.94);
        s.sound(t + 282, "ping", 0.54, 1.4);
        t += 1040;
        break;
    }
  }
  // The numeric share must not signal a change while the street is face down.
  if (s.g.runout)
    s.table
      .querySelectorAll<HTMLElement>(".equity")
      .forEach((el) => s.clock.mask(el, t));
  if (s.g.done && s.g.seats[0].playing && !s.g.seats[0].won)
    s.sound(t, "click", 0.47, 0.54);
}
