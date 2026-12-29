import { useEffect, useMemo, useRef, useState } from "react";
import type { KeyboardEvent } from "react";
import { fmt } from "../types";
import { Slider } from "../ui/Slider";
import { raiseGrid } from "./raiseGrid";
import "./raise.css";

type AmountProps = {
  min: number;
  max: number;
  big: number;
  calledPot: number;
  value: number;
  change: (value: number) => void;
  busy: boolean;
};

function RaiseSlider({
  min,
  max,
  big,
  calledPot,
  value,
  change,
  busy,
}: AmountProps) {
  const rail = useRef<HTMLSpanElement>(null);
  const [dragging, drag] = useState(false);
  const [width, resize] = useState(0);
  useEffect(() => {
    const observer = new ResizeObserver(([entry]) =>
      resize(entry.contentRect.width),
    );
    observer.observe(rail.current!);
    return () => observer.disconnect();
  }, []);
  const { ticks, position, snap } = useMemo(
    () => raiseGrid(min, max, big, calledPot, width),
    [min, max, big, calledPot, width],
  );
  const current = Number.isFinite(value)
    ? Math.min(max, Math.max(min, Math.round(value)))
    : min;
  function nudge(e: KeyboardEvent<HTMLInputElement>) {
    if (!e.key.startsWith("Arrow")) return;
    e.preventDefault();
    const up = e.key === "ArrowRight" || e.key === "ArrowUp";
    if (e.shiftKey || !ticks.length) {
      change(Math.min(max, Math.max(min, current + (up ? 1 : -1))));
      return;
    }
    const next = up
      ? ticks.find((t) => t.value > current)
      : [...ticks].reverse().find((t) => t.value < current);
    change(next?.value ?? (up ? max : min));
  }

  // Some readers announce the native value even with aria-valuetext. Keep
  // it in chips for keyboard and accessibility, projecting only the thumb.
  // Switch to native track coordinates for the lifetime of a pointer drag.
  const at = position(current);
  return (
    <Slider
      railRef={rail}
      aria-label="下注滑块"
      aria-valuenow={current}
      aria-valuetext={fmt(current) + " 筹码"}
      title={
        ticks.length ? "方向键切换 BB 刻度，Shift + 方向键微调" : "方向键微调"
      }
      min={min}
      max={max}
      step="any"
      value={dragging ? min + at * (max - min) : current}
      projection={dragging ? undefined : { at, width }}
      disabled={busy || min === max}
      onPointerDown={(e) => {
        if (!e.isPrimary || e.button !== 0 || e.currentTarget.disabled) return;
        e.currentTarget.setPointerCapture(e.pointerId);
        drag(true);
      }}
      onLostPointerCapture={() => drag(false)}
      onPointerCancel={() => drag(false)}
      onPointerUp={() => drag(false)}
      onKeyDown={nudge}
      onChange={(e) => {
        const raw = e.currentTarget.valueAsNumber;
        change(dragging ? snap((raw - min) / (max - min)) : Math.round(raw));
      }}
    >
      {ticks.map(({ value, at, label }) => (
        <i
          key={value}
          data-value={value}
          data-label={label}
          style={{ left: at * 100 + "%" }}
        />
      ))}
    </Slider>
  );
}

export function RaiseAmount(props: AmountProps & { top: number }) {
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
