import { useEffect, useMemo, useRef, useState } from "react";
import type { KeyboardEvent } from "react";
import { fmt } from "../types";
import { raiseGrid } from "./raiseGrid";
import "./raise.css";

type AmountProps = {
  min: number;
  max: number;
  big: number;
  value: number;
  change: (value: number) => void;
  busy: boolean;
};

function RaiseSlider({ min, max, big, value, change, busy }: AmountProps) {
  const rail = useRef<HTMLDivElement>(null);
  const [width, resize] = useState(0);
  useEffect(() => {
    const observer = new ResizeObserver(([entry]) =>
      resize(entry.contentRect.width),
    );
    observer.observe(rail.current!);
    return () => observer.disconnect();
  }, []);
  const { ticks, step, snap } = useMemo(
    () => raiseGrid(min, max, big, width),
    [min, max, big, width],
  );
  const current = Number.isFinite(value)
    ? Math.min(max, Math.max(min, Math.round(value)))
    : min;
  const progress = ((current - min) * 100) / (max - min || 1);
  function nudge(e: KeyboardEvent<HTMLInputElement>) {
    if (!e.key.startsWith("Arrow")) return;
    e.preventDefault();
    const up = e.key === "ArrowRight" || e.key === "ArrowUp";
    const unit = e.shiftKey || !ticks.length ? 1 : step;
    const next = up
      ? (Math.floor(current / unit) + 1) * unit
      : (Math.ceil(current / unit) - 1) * unit;
    change(Math.min(max, Math.max(min, next)));
  }

  return (
    <div className="raise-slider">
      <div className="raise-rail" ref={rail} aria-hidden="true">
        <div style={{ width: progress + "%" }} />
        {ticks.map((left) => (
          <i key={left} style={{ left: left + "%" }} />
        ))}
      </div>
      <input
        type="range"
        aria-label="下注滑块"
        aria-valuetext={fmt(current) + " 筹码"}
        title={
          ticks.length
            ? `每格 ${fmt(step / big)} BB · 方向键切换刻度，Shift + 方向键微调`
            : "方向键微调"
        }
        min={min}
        max={max}
        step={1}
        value={current}
        disabled={busy || min === max}
        onKeyDown={nudge}
        onChange={(e) => change(snap(e.currentTarget.valueAsNumber))}
      />
    </div>
  );
}

export function RaiseAmount(
  props: AmountProps & {
    top: number;
    calledPot: number;
  },
) {
  const { min, max, value, top, calledPot, busy, change } = props;
  const amount = (f: number) =>
    Math.min(max, Math.max(min, top + Math.round(calledPot * f)));
  const presets = [
    ["MIN", min],
    ["½ POT", amount(0.5)],
    ["¾ POT", amount(0.75)],
    ["POT", amount(1)],
  ] as const;
  return (
    <div className="amount">
      <div className="raise-presets">
        {presets.map(([label, target]) => (
          <button
            key={label}
            disabled={busy}
            onClick={() => change(target)}
            title={"加到 " + fmt(target)}
          >
            {label}
          </button>
        ))}
      </div>
      <div className="raise-adjust">
        <RaiseSlider {...props} />
        <input
          aria-label="目标总额"
          type="number"
          min={min}
          max={max}
          step={1}
          value={Number.isFinite(value) ? value : ""}
          disabled={busy}
          onChange={(e) => change(e.currentTarget.valueAsNumber)}
        />
      </div>
    </div>
  );
}
