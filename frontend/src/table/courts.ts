import type { surface } from "./art";

type Brush = Pick<ReturnType<typeof surface>, "rect" | "line" | "c">;
const ink = "#201932",
  gold = "#f4ab38",
  light = "#fff1a0",
  ivory = "#fff0ce";
const palettes: Record<string, string[]> = {
  s: ["#342562", "#7954a8", "#69ccdf", "#958ad2", "#513759"],
  h: ["#912042", "#ed4362", "#ffb594", "#ff7693", "#8a3747"],
  c: ["#0b4942", "#188264", "#94d447", "#70c490", "#695238"],
  d: ["#933139", "#e9632a", "#ffcb42", "#fe9857", "#9b4333"],
};

type Crest =
  | "crown"
  | "tiara"
  | "beret"
  | "turban"
  | "helmet"
  | "wings"
  | "cap"
  | "wreath"
  | "hood"
  | "diadem"
  | "veil"
  | "plume";
type Relic =
  | "moon"
  | "sword"
  | "rose"
  | "wand"
  | "leaf"
  | "sun"
  | "axe"
  | "cup"
  | "pike"
  | "key"
  | "torch"
  | "bow";
type Portrait = [Crest, Relic, string, string, boolean];
// Individual silhouettes, regalia and court colours for all twelve figures.
const designs: Record<string, Portrait> = {
  Js: ["helmet", "axe", "#efaa72", "#2f296c", true],
  Qs: ["veil", "moon", "#df947c", "#272049", false],
  Jh: ["cap", "cup", "#b96344", "#241734", false],
  Kh: ["plume", "pike", "#f2a579", "#70304a", true],
  Qc: ["wreath", "bow", "#b97550", "#2a2230", false],
  Kc: ["hood", "key", "#995637", "#fed19b", true],
  Jd: ["wings", "torch", "#e49455", "#3c2530", true],
  Qd: ["diadem", "wand", "#8f452f", "#2e1844", true],
  Kd: ["turban", "sun", "#ca713e", "#321929", false],
  Ks: ["crown", "sword", "#c78160", "#ddd5fa", false],
  Qh: ["tiara", "rose", "#ffc999", "#882546", true],
  Jc: ["beret", "leaf", "#e19a62", "#55304b", false],
};

export function drawCourt(brush: Brush, r: string, s: string, suitInk: string) {
  const { rect, line, c } = brush;
  const [lo, hi, trim, accent, shade] = palettes[s];
  const [crest, relic, skin, hair, flip] = designs[r + s];
  function poly(col: string, ...xy: number[]) {
    const pts = Array.from({ length: xy.length / 2 }, (_, i) => [
      xy[2 * i],
      xy[2 * i + 1],
    ]);
    const ys = pts.map((p) => p[1]);
    for (let y = Math.min(...ys); y <= Math.max(...ys); y++) {
      const cut: number[] = [];
      pts.forEach(([x1, y1], i) => {
        const [x2, y2] = pts[(i + 1) % pts.length];
        if (y1 > y !== y2 > y)
          cut.push(x1 + ((y - y1) * (x2 - x1)) / (y2 - y1));
      });
      cut.sort((a, b) => a - b);
      for (let i = 0; i < cut.length; i += 2)
        rect(cut[i], y, cut[i + 1] - cut[i], 1, col);
    }
  }
  function gem(x: number, y: number, col: string, k = 3) {
    for (let j = -k; j <= k; j++)
      rect(x - k + Math.abs(j), y + j, 1 + 2 * (k - Math.abs(j)), 1, col);
  }
  function headgear() {
    switch (crest) {
      case "helmet":
        poly(
          ink,
          20,
          28,
          20,
          17,
          25,
          10,
          34,
          8,
          43,
          13,
          45,
          20,
          29,
          21,
          25,
          28,
        );
        poly(
          accent,
          22,
          25,
          22,
          17,
          28,
          11,
          35,
          11,
          41,
          14,
          42,
          18,
          28,
          20,
          25,
          25,
        );
        poly(hi, 22, 18, 25, 14, 37, 10, 42, 15, 29, 15);
        rect(24, 17, 19, 2, light);
        line(27, 11, 34, 6, trim, 3);
        line(34, 6, 44, 9, trim, 2);
        rect(35, 9, 2, 7, ivory);
        break;
      case "veil":
        poly(
          ink,
          18,
          38,
          19,
          16,
          23,
          10,
          36,
          5,
          45,
          14,
          42,
          20,
          35,
          14,
          29,
          20,
          24,
          36,
        );
        poly(
          hi,
          20,
          34,
          21,
          17,
          24,
          12,
          36,
          7,
          43,
          14,
          41,
          17,
          35,
          12,
          26,
          19,
          23,
          34,
        );
        line(20, 29, 24, 13, trim);
        line(24, 13, 36, 7, trim);
        gem(34, 13, gold, 4);
        gem(34, 13, light, 2);
        rect(28, 28, 14, 5, lo);
        line(30, 28, 42, 28, trim);
        break;
      case "cap":
        poly(ink, 16, 23, 21, 10, 30, 6, 44, 12, 46, 18, 26, 20);
        poly(hi, 19, 18, 23, 12, 31, 8, 42, 13, 43, 17, 24, 17);
        rect(20, 16, 24, 2, ivory);
        gem(19, 21, gold, 3);
        gem(37, 15, trim, 3);
        break;
      case "plume":
        poly(ink, 22, 18, 20, 6, 29, 11, 35, 5, 38, 11, 44, 7, 43, 19);
        poly(gold, 24, 17, 23, 10, 29, 14, 35, 8, 38, 14, 42, 11, 41, 17);
        line(25, 17, 40, 17, light, 2);
        poly(lo, 19, 5, 26, 6, 32, 13, 24, 12);
        line(20, 5, 30, 13, trim, 2);
        gem(34, 16, hi, 2);
        break;
      case "wreath":
        poly(ink, 21, 24, 24, 9, 33, 6, 42, 10, 45, 18, 34, 16, 27, 19);
        poly(hair, 22, 21, 26, 10, 34, 8, 40, 10, 43, 17, 32, 14, 27, 18);
        for (const [x, y] of [
          [23, 18],
          [25, 13],
          [30, 11],
          [35, 12],
          [40, 14],
        ]) {
          gem(x, y, lo, 4);
          gem(x, y, trim, 2);
        }
        gem(25, 16, ivory, 3);
        gem(25, 16, gold, 1);
        break;
      case "hood":
        poly(ink, 16, 34, 19, 13, 29, 5, 37, 7, 45, 17, 30, 20, 27, 34);
        poly(lo, 18, 33, 21, 14, 29, 7, 36, 9, 42, 16, 28, 19, 24, 33);
        line(21, 29, 26, 16, hi, 3);
        line(26, 16, 42, 14, trim, 2);
        gem(26, 16, gold, 3);
        rect(36, 21, 6, 4, ink);
        rect(37, 21, 3, 2, light);
        line(29, 20, 36, 22, ink);
        break;
      case "wings":
        poly(ink, 20, 7, 31, 13, 36, 8, 45, 17, 41, 20, 24, 19);
        poly(hi, 24, 11, 31, 15, 36, 11, 42, 17, 27, 17);
        for (let j = 0; j < 3; j++)
          line(19, 7 + j * 4, 29, 16 + j * 2, j % 2 ? ivory : gold, 2);
        gem(36, 15, trim, 3);
        break;
      case "diadem":
        poly(ink, 20, 12, 29, 6, 35, 12, 40, 6, 45, 13, 41, 19, 24, 21);
        poly(hi, 23, 13, 29, 9, 35, 15, 40, 9, 43, 14, 40, 17, 25, 19);
        for (let j = 0; j < 4; j++) gem(24 + j * 5, 17 - j, light, 2);
        gem(33, 11, light, 5);
        gem(33, 11, lo, 3);
        gem(33, 10, trim, 1);
        break;
      case "turban":
        poly(ink, 19, 15, 24, 8, 38, 6, 45, 11, 46, 17, 26, 21);
        poly(ivory, 21, 14, 25, 10, 38, 8, 44, 12, 44, 16, 26, 19);
        line(23, 14, 41, 9, hi, 2);
        line(26, 17, 43, 12, gold, 2);
        gem(37, 14, ink, 5);
        gem(37, 14, gold, 4);
        gem(37, 14, lo, 2);
        break;
      case "crown":
        poly(ink, 23, 6, 30, 11, 34, 5, 40, 11, 46, 6, 44, 20, 25, 19);
        poly(gold, 25, 9, 31, 14, 34, 7, 39, 14, 44, 10, 43, 18, 26, 18);
        rect(27, 15, 15, 1, light);
        gem(34, 14, hi, 2);
        break;
      case "tiara":
        poly(ink, 22, 12, 28, 6, 33, 11, 39, 5, 45, 14, 43, 22, 30, 19);
        poly(gold, 24, 12, 28, 9, 33, 14, 39, 8, 43, 14, 41, 19, 30, 17);
        gem(38, 13, light, 3);
        gem(38, 13, hi, 2);
        rect(26, 13, 2, 2, ivory);
        break;
      case "beret":
        poly(ink, 21, 16, 26, 10, 41, 9, 46, 14, 44, 19, 24, 19);
        poly(hi, 23, 15, 29, 11, 40, 11, 44, 14, 42, 17, 24, 17);
        line(31, 18, 21, 8, light, 2);
        rect(20, 6, 6, 3, trim);
        gem(30, 16, gold, 2);
        break;
    }
  }
  function emblem() {
    rect(49, 22, 3, 27, ink);
    rect(50, 22, 1, 26, gold);
    switch (relic) {
      case "axe":
        poly(ink, 46, 12, 56, 6, 57, 27, 46, 22);
        poly("#979bd5", 47, 13, 55, 9, 55, 24, 47, 21);
        rect(54, 11, 2, 11, ivory);
        rect(49, 10, 3, 16, lo);
        gem(50, 17, trim, 2);
        break;
      case "moon":
        gem(50, 16, ink, 7);
        gem(50, 16, light, 6);
        gem(53, 14, ivory, 5);
        gem(54, 12, hi, 2);
        gem(50, 25, trim, 2);
        break;
      case "cup":
        poly(ink, 44, 17, 57, 17, 54, 27, 50, 30, 46, 27);
        poly(gold, 46, 19, 55, 19, 53, 26, 50, 28, 48, 26);
        rect(46, 20, 9, 2, lo);
        rect(46, 31, 9, 2, gold);
        gem(50, 12, hi, 3);
        gem(50, 12, light, 1);
        break;
      case "pike":
        gem(50, 17, ink, 6);
        gem(50, 17, gold, 4);
        poly(ink, 50, 5, 54, 19, 47, 19);
        poly(ivory, 50, 8, 52, 18, 49, 18);
        line(51, 23, 55, 30, hi, 2);
        break;
      case "bow":
        poly(ink, 46, 8, 55, 18, 57, 28, 53, 42, 48, 40, 54, 27, 52, 19);
        line(47, 10, 54, 19, gold, 2);
        line(54, 19, 55, 28, gold, 2);
        line(55, 28, 50, 41, gold, 2);
        line(46, 9, 48, 39, lo);
        line(44, 25, 55, 25, ink);
        gem(54, 25, trim, 2);
        break;
      case "key":
        gem(50, 16, ink, 7);
        gem(50, 16, gold, 5);
        gem(50, 16, lo, 3);
        rect(50, 22, 2, 10, light);
        rect(46, 28, 5, 2, gold);
        rect(47, 32, 4, 2, gold);
        break;
      case "torch":
        poly(ink, 46, 26, 44, 16, 49, 6, 52, 14, 55, 10, 56, 22, 53, 26);
        poly(hi, 48, 25, 46, 16, 49, 10, 52, 18, 54, 15, 54, 21, 52, 25);
        gem(50, 20, light, 3);
        rect(45, 25, 10, 3, lo);
        rect(46, 25, 8, 1, light);
        break;
      case "wand":
        gem(50, 15, ink, 7);
        gem(50, 15, lo, 6);
        gem(50, 15, trim, 4);
        line(50, 10, 50, 20, ivory);
        line(46, 15, 54, 15, ivory);
        rect(48, 22, 5, 4, gold);
        break;
      case "sun":
        for (let i = 0; i < 8; i++)
          line(
            50,
            16,
            50 + 7 * Math.sin(i * 0.7854),
            16 + 9 * Math.cos(i * 0.7854),
            lo,
            2,
          );
        gem(50, 16, ink, 6);
        gem(50, 16, trim, 5);
        gem(50, 16, hi, 3);
        gem(50, 16, light, 2);
        break;
      case "sword":
        poly(ink, 46, 13, 51, 6, 55, 13, 53, 36, 47, 36);
        poly("#77a6c8", 48, 13, 51, 9, 53, 13, 52, 34, 49, 34);
        rect(49, 13, 1, 20, ivory);
        rect(44, 33, 12, 4, ink);
        rect(45, 34, 10, 2, gold);
        break;
      case "rose":
        line(50, 31, 46, 26, "#1e803e", 2);
        line(51, 28, 54, 24, "#1e803e", 2);
        gem(50, 18, ink, 6);
        rect(46, 15, 9, 7, lo);
        gem(50, 17, hi, 4);
        gem(50, 17, trim, 2);
        rect(49, 17, 2, 2, lo);
        break;
      case "leaf":
        for (const [x, y] of [
          [46, 17],
          [51, 11],
          [54, 20],
          [47, 24],
        ]) {
          gem(x, y, ink, 4);
          gem(x, y, hi, 3);
          gem(x, y, trim, 1);
          line(x, y, 50, y + 6, lo);
        }
        break;
    }
    rect(47, 38, 7, 6, ink);
    rect(48, 39, 5, 4, skin);
    rect(48, 41, 4, 1, shade);
  }
  function portrait() {
    // Mantle and lapels
    poly(ink, 16, 49, 18, 37, 25, 33, 42, 31, 53, 40, 56, 49);
    poly(lo, 18, 49, 20, 38, 27, 34, 42, 33, 53, 43, 54, 49);
    poly(hi, 21, 49, 22, 39, 29, 35, 44, 47, 44, 49);
    line(20, 40, 30, 48, gold, 2);
    line(20, 43, 26, 48, light);
    line(26, 34, 39, 47, ink, 3);
    line(27, 34, 40, 47, gold, 2);
    line(41, 35, 34, 43, trim, 2);
    gem(36, 43, ink, 4);
    gem(36, 43, light, 3);
    gem(36, 43, suitInk, 2);
    rect(30, 30, 9, 6, ink);
    rect(31, 31, 7, 5, skin);
    // Hair, cheek, profile and eye
    const length = r === "Q" ? 40 : r === "K" ? 35 : 32;
    poly(
      ink,
      21,
      21,
      27,
      13,
      40,
      12,
      44,
      20,
      43,
      24,
      46,
      27,
      43,
      28,
      42,
      33,
      36,
      35,
      29,
      32,
      28,
      length,
      21,
      length - 2,
    );
    poly(
      hair,
      23,
      21,
      28,
      16,
      35,
      17,
      34,
      28,
      28,
      30,
      27,
      length - 2,
      23,
      length - 4,
    );
    for (let j = 0; j < 3; j++)
      rect(22 + 3 * j, 20 + (j % 2) * 3, 1, length - 25, shade);
    poly(
      skin,
      29,
      19,
      40,
      17,
      42,
      21,
      41,
      24,
      44,
      26,
      41,
      27,
      41,
      31,
      37,
      33,
      31,
      29,
      30,
      25,
    );
    rect(29, 21, 3, 5, shade);
    rect(28, 24, 3, 3, skin);
    rect(35, 21, 6, 1, ink);
    rect(37, 22, 4, 3, ivory);
    rect(38, 22, 2, 3, ink);
    rect(34, 26, 4, 1, "#c86b54");
    rect(38, 29, 4, 1, ink);
    rect(41, 26, 2, 1, shade);
    if (r === "K") {
      poly(ink, 28, 26, 35, 29, 38, 27, 43, 29, 42, 35, 36, 40, 29, 34);
      poly(hair, 30, 28, 35, 31, 39, 29, 41, 31, 40, 35, 36, 38, 31, 33);
      line(33, 31, 35, 35, shade);
      rect(37, 31, 4, 1, ink);
    } else if (r === "Q") {
      gem(29, 28, ink, 3);
      gem(29, 28, light, 2);
      rect(38, 29, 3, 1, hi);
      rect(34, 20, 2, 1, ink);
      rect(35, 23, 2, 1, ink);
    } else {
      rect(25, 28, 5, 2, trim);
      rect(19, 31, 8, 2, accent);
    }
    headgear();
    emblem();
  }
  rect(16, 5, 40, 88, ink);
  rect(17, 6, 38, 86, gold);
  rect(18, 7, 36, 84, ivory);
  for (let k = 0; k < 2; k++) {
    c.save();
    if (k) {
      c.translate(72, 98);
      c.rotate(Math.PI);
    }
    if (flip) {
      c.translate(72, 0);
      c.scale(-1, 1);
    }
    c.beginPath();
    c.rect(14, 4, 44, 45);
    c.clip();
    portrait();
    c.restore();
  }
  rect(16, 48, 40, 2, ink);
  rect(18, 48, 36, 1, gold);
  for (let i = 0; i < 2; i++) {
    c.save();
    if (i) {
      c.translate(72, 98);
      c.rotate(Math.PI);
    }
    c.beginPath();
    c.rect(29, 43, 14, 6);
    c.clip();
    gem(36, 49, ink, 5);
    gem(36, 49, light, 4);
    gem(36, 49, suitInk, 2);
    c.restore();
  }
}
