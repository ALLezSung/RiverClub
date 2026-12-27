import { memo, useLayoutEffect, useRef } from "react";
import { breakdown, paintChips } from "./chipArt";
import { fmt } from "../types";

export const Chips = memo(function Chips({
  amount,
  kind = "pot",
}: {
  amount: number;
  kind?: "bet" | "stack" | "pot";
}) {
  const ref = useRef<HTMLCanvasElement>(null);
  const stacks = breakdown(amount);
  useLayoutEffect(() => paintChips(ref.current!, stacks), [stacks]);
  return (
    <canvas
      ref={ref}
      className={"chips chips-" + kind}
      aria-label={"筹码 " + fmt(amount)}
      title={stacks
        .map(({ value, count }) => fmt(value) + " × " + count)
        .join("，")}
    />
  );
});
