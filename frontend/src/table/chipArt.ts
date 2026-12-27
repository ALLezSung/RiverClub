import { surface } from "./art";

const values = [1000000, 100000, 25000, 5000, 1000, 500, 100, 25, 5, 1];
const inks = [
  ["#a1f6ee", "#24838c", "#164760"],
  ["#ffa5d1", "#d74e88", "#801451"],
  ["#a791ff", "#6549c4", "#362577"],
  ["#ffab63", "#ea6339", "#843035"],
  ["#ffdc69", "#e89625", "#926126"],
  ["#9ddfff", "#4289cd", "#235084"],
  ["#fa7274", "#db3c54", "#82203d"],
  ["#62dcad", "#20a780", "#17544c"],
  ["#af84da", "#9755a9", "#5b2c6e"],
  ["#fdf1d8", "#bbadb5", "#826679"],
];
type Stack = { value: number; count: number };
export function breakdown(amount: number): Stack[] {
  const stacks = [];
  for (const value of values) {
    const count = Math.floor(amount / value);
    if (count > 0) stacks.push({ value, count });
    amount %= value;
  }
  return stacks;
}
// Shared with the payout animation. Keep the same token size and palette.
const width = 48,
  height = 32;
const tiles = new Map<number, HTMLCanvasElement>();
function token(value: number) {
  if (tiles.has(value)) return tiles.get(value)!;
  const { el, rect } = surface(width, height);
  const [top, mid, low] = inks[values.indexOf(value)];
  function oval(y: number, rx: number, ry: number, k: string) {
    for (let j = -ry; j <= ry; j++) {
      const w = Math.sqrt(1 - (j / (ry + 0.45)) ** 2) * rx;
      rect(24 - w, y + j, w * 2, 1, k);
    }
  }
  const edge = "#131126",
    pearl = "#fff2c9";
  oval(19, 24, 12, low);
  rect(0, 11, 48, 10, low);
  oval(18, 22, 12, mid);
  rect(2, 10, 44, 11, mid);
  rect(5, 13, 8, 13, top);
  rect(18, 14, 10, 16, pearl);
  rect(34, 13, 8, 13, top);
  oval(12, 24, 10, edge);
  oval(10, 23, 10, top);
  oval(11, 22, 9, mid);
  for (let i = 0; i < 6; i++) {
    const t = (i * Math.PI) / 3;
    rect(20 + 19 * Math.cos(t), 8 + 7 * Math.sin(t), 8, 5, pearl);
  }
  oval(10, 14, 7, low);
  oval(11, 13, 6, top);
  oval(11, 11, 5, mid);
  rect(17, 10, 14, 3, pearl);
  rect(20, 8, 8, 7, pearl);
  tiles.set(value, el);
  return el;
}

// Only the highest denomination can reach double digits. Keep space for
// every smaller denomination and cap the artwork, never the tooltip.
function splitStacks(stacks: Stack[]) {
  const [largest, ...rest] = stacks;
  if (!largest || largest.count <= 12) return stacks;
  const columns = Math.min(
    4,
    values.length - rest.length,
    Math.ceil(largest.count / 12),
  );
  const split = Array.from({ length: columns }, (_, i) => ({
    value: largest.value,
    count: Math.min(25, Math.floor((largest.count + i) / columns)),
  }));
  return [...split, ...rest];
}

export function paintChips(canvas: HTMLCanvasElement, stacks: Stack[]) {
  const piles = splitStacks(stacks);
  const twoRows = piles.length > 5;
  const split = twoRows
    ? Math.max(4, Math.ceil(piles.length / 2))
    : piles.length;
  const back = piles.slice(0, split);
  const front = piles.slice(split);
  // The front row overlaps just the rims. Reserve the height of its
  // tallest tower so that even a single chip behind it stays visible.
  const stride = 38;
  const offset = (Math.max(1, back.length - front.length) * stride) / 2;
  const lift = ({ count }: Stack) =>
    Math.min(twoRows ? 32 : 58, (count - 1) * 7);
  const rowGap = twoRows ? height - 8 + Math.max(...front.map(lift)) : 0;
  canvas.width =
    width +
    Math.max(0, back.length - 1) * stride +
    (twoRows && back.length === front.length ? offset : 0);
  canvas.height = Math.max(
    62,
    height + rowGap + Math.max(0, ...back.map(lift)),
  );

  const ctx = canvas.getContext("2d")!;
  const base = canvas.height - height;
  function drawRow(row: Stack[], left: number, bottom: number) {
    row.forEach((pile, i) => {
      const image = token(pile.value);
      const step = lift(pile) / Math.max(1, pile.count - 1);
      for (let j = 0; j < pile.count; j++) {
        ctx.drawImage(image, left + i * stride, bottom - Math.round(j * step));
      }
    });
  }
  drawRow(back, 0, base - rowGap);
  drawRow(front, offset, base);
}
