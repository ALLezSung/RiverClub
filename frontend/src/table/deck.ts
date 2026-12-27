import { surface } from "./art";
import { drawCourt } from "./courts";

export type Ink = "classic" | "four";
export const ranks = "23456789TJQKA";
export const suits = "shcd";
export const codes = [...suits].flatMap((s) => [...ranks].map((r) => r + s));
const red = "#d51d46",
  black = "#161933";
const colors: Record<Ink, string[]> = {
  classic: [black, red, black, red],
  four: ["#163a84", red, "#00654d", "#d55708"],
};
// Five-column lettering, with a condensed companion cut for the ten.
const alphabet: Record<string, string> = {
  A: "01110/11011/11011/11011/11111/11011/11011",
  K: "11011/11011/11110/11100/11110/11011/11011",
  Q: "01110/11011/11011/11011/11011/11110/01111",
  J: "01111/00011/00011/00011/11011/11011/01110",
  T: "010111/110101/010101/010101/010101/010101/010111",
  "2": "01110/11011/00011/00110/01100/11000/11111",
  "3": "11110/00011/00011/01110/00011/00011/11110",
  "4": "00110/01110/11110/10110/11111/00110/00110",
  "5": "11111/11000/11000/11110/00011/11011/01110",
  "6": "00111/01100/11000/11110/11011/11011/01110",
  "7": "11111/00011/00011/00110/01100/01100/01100",
  "8": "01110/11011/11011/01110/11011/11011/01110",
  "9": "01110/11011/11011/01111/00011/00110/11100",
};
const shapes: Record<string, string> = {
  s: "00000100000/00001110000/00011111000/00111111100/01111111110/11111111111/11111111111/11111111111/01110101110/00001110000/00011111000",
  h: "00000000000/01110001110/11111011111/11111111111/11111111111/01111111110/00111111100/00011111000/00001110000/00000100000/00000000000",
  d: "00000100000/00001110000/00011111000/00111111100/01111111110/11111111111/01111111110/00111111100/00011111000/00001110000/00000100000",
  c: "00001110000/00011111000/00011111000/00001110000/01101110110/11111111111/11111111111/11111111111/01101110110/00001110000/00011111000",
};
type Pip = [number, number];
export function pips(rank: string): Pip[] {
  const n = rank === "T" ? 10 : Number(rank);
  if (rank === "A") return [[36, 49]];
  if (!n) return [];
  if (n <= 3)
    return [[36, 15], [36, 83], ...(n === 3 ? [[36, 49] as Pip] : [])];
  const rows = n >= 9 ? [14, 37, 61, 84] : n >= 6 ? [15, 49, 83] : [15, 83];
  const spots = rows.flatMap(
    (y) =>
      [
        [23, y],
        [49, y],
      ] as Pip[],
  );
  if (n === 5 || n === 9) spots.push([36, 49]);
  if (n === 7 || n === 8) spots.push([36, 32]);
  if (n === 8) spots.push([36, 66]);
  if (n === 10) spots.push([36, 25], [36, 73]);
  return spots;
}

export function card(code: string, ink: Ink = "classic") {
  const { el, c, rect, line } = surface(72, 100);
  const frame = (x: number, y: number, w: number, h: number, col: string) => {
    rect(x + 3, y, w - 6, h, col);
    rect(x + 1, y + 1, w - 2, h - 2, col);
    rect(x, y + 3, w, h - 6, col);
  };
  frame(0, 0, 72, 100, "#231b36");
  frame(1, 1, 70, 98, "#ac8890");
  frame(1, 1, 70, 96, "#d7c6b9");
  frame(1, 1, 70, 95, "#fff5db");
  frame(2, 2, 68, 93, "#fffcf0");
  rect(4, 1, 64, 2, "#ffffff");
  rect(1, 4, 1, 87, "#fff");
  rect(5, 96, 62, 1, "#f3d8c9");
  function stamp(grid: string, x: number, y: number, s: number, col: string) {
    grid.split("/").forEach((row, j) =>
      [...row].forEach((p, i) => {
        if (p === "1") rect(x + i * s, y + j * s, s, s, col);
      }),
    );
  }
  function pip(
    suit: string,
    x: number,
    y: number,
    size: number,
    col: string,
    down = false,
  ) {
    c.save();
    c.translate(x, y);
    if (down) c.rotate(Math.PI);
    // Scale on an integer grid, including the small index cut.
    const tile = shapes[suit].split("/");
    const left = -Math.floor(size / 2);
    for (let i = 0; i < size; i++)
      for (let j = 0; j < size; j++)
        if (
          tile[Math.floor(((i + 0.5) * 11) / size)][
            Math.floor(((j + 0.5) * 11) / size)
          ] === "1"
        )
          rect(left + j, left + i, 1, 1, col);
    c.restore();
  }
  if (!code) {
    frame(3, 3, 66, 92, "#281c54");
    frame(5, 5, 62, 88, "#cdb8ec");
    frame(6, 6, 60, 86, "#361f62");
    for (let i = 7; i < 65; i++)
      for (let j = 7; j < 91; j++) {
        if ((i + j) % 10 === 0 || (i - j) % 10 === 0)
          rect(i, j, 1, 1, "#7754a0");
        if ((i + j) % 10 === 5 && (i - j) % 10 === 5)
          rect(i, j, 1, 1, "#e090bc");
      }
    for (const sign of [1, -1]) {
      line(36, 49 + sign * 31, 60, 49, "#ffcb7e", 2);
      line(36, 49 + sign * 31, 12, 49, "#ffcb7e", 2);
      for (let i = 0; i < 27; i++)
        rect(36 - i * 0.82, 49 + sign * (26 - i), 1 + i * 1.64, 1, "#251a4d");
      for (let i = 0; i < 4; i++)
        rect(25 + i * 2, 49 + sign * (13 + i * 2), 22 - i * 4, 1, "#f27b93");
    }
    pip("s", 36, 49, 21, "#ffd178");
    for (const x of [12, 60])
      for (const y of [12, 86]) pip("d", x, y, 7, "#f6c286");
    return el;
  }
  const [r, s] = code,
    col = colors[ink][suits.indexOf(s)];
  for (let k = 0; k < 2; k++) {
    c.save();
    if (k) {
      c.translate(72, 98);
      c.rotate(Math.PI);
    }
    stamp(alphabet[r], r === "T" ? 3 : 4, 5, 2, col);
    pip(s, 9, 26, 11, col);
    c.restore();
  }
  if ("JQK".includes(r)) drawCourt({ rect, line, c }, r, s, col);
  for (const [x, y] of pips(r)) {
    const size = r === "A" ? 40 : r === "2" || r === "3" ? 18 : 14;
    if (r === "A") pip(s, x, y + 2, size, "#d4bbae");
    pip(s, x, y, size, col, y > 49);
  }
  return el;
}

const cache = new Map<string, string>();
export function cardUrl(code: string, mode: Ink) {
  const id = code ? code + mode : "back";
  if (!cache.has(id)) cache.set(id, card(code, mode).toDataURL());
  return cache.get(id)!;
}
