import { useLayoutEffect, useRef } from "react";
import { surface } from "./art";
import { fmt } from "../types";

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
export function breakdown(amount: number) {
  const stacks = [];
  for (const value of values) {
    const count = Math.floor(amount / value);
    if (count > 0) stacks.push({ value, count });
    amount %= value;
  }
  return stacks;
}
const tiles = new Map<number, HTMLCanvasElement>();
export function token(value: number) {
  if (tiles.has(value)) return tiles.get(value)!;
  const { el, c, rect } = surface(48, 32);
  const [top, mid, low] = inks[values.indexOf(value)];
  function oval(y: number, rx: number, ry: number, k: string) {
    for (let j = -ry; j <= ry; j++) {
      const w = Math.sqrt(1 - (j / (ry + 0.45)) ** 2) * rx;
      rect(24 - w, y + j, w * 2, 1, k);
    }
  }
  oval(20, 24, 11, "#0a1325a0");
  oval(18, 23, 12, "#17152e");
  oval(17, 22, 12, low);
  for (const x of [3, 10, 21, 34, 42])
    rect(x, 16, x === 21 ? 6 : 4, x === 21 ? 13 : 10, "#bbaca2");
  oval(13, 23, 12, mid);
  oval(12, 22, 11, top);
  for (let i = 0; i < 10; i++) {
    const t = i * 0.62832;
    rect(22 + 19 * Math.cos(t), 10 + 9 * Math.sin(t), 5, 4, "#ffefd1");
  }
  oval(12, 16, 9, low);
  oval(12, 15, 8, "#fff3c9");
  oval(12, 14, 7, mid);
  c.textAlign = "center";
  c.textBaseline = "middle";
  c.font = "bold 12px Consolas, monospace";
  c.fillStyle = "#1c1730";
  c.fillText(
    value >= 1e6 ? "1M" : value >= 1000 ? value / 1000 + "K" : String(value),
    24,
    13,
    24,
  );
  tiles.set(value, el);
  return el;
}

export function Chips({
  amount,
  kind = "pot",
}: {
  amount: number;
  kind?: "bet" | "stack" | "pot";
}) {
  const ref = useRef<HTMLCanvasElement>(null);
  useLayoutEffect(() => {
    const c = ref.current!.getContext("2d")!;
    const n = kind === "pot" ? 3 : kind === "stack" ? 2 : 1;
    const piles = breakdown(amount).slice(0, n);
    c.clearRect(0, 0, 120, 70);
    c.imageSmoothingEnabled = false;
    for (const [i, { value, count }] of piles.entries()) {
      const x = 36 + Math.round((i - (piles.length - 1) / 2) * 34);
      const y = 34 - (piles.length === 3 && i === 0 ? 5 : 0);
      for (let j = 0; j < Math.min(count, kind === "bet" ? 4 : 8); j++)
        c.drawImage(token(value), x, y - j * 4);
    }
  }, [amount, kind]);
  return (
    <canvas
      ref={ref}
      className={"chips chips-" + kind}
      width={120}
      height={70}
      aria-label={"筹码 " + fmt(amount)}
      title={breakdown(amount)
        .map((v) => fmt(v.value) + " × " + v.count)
        .join(" · ")}
    />
  );
}
