import type { ComponentProps, CSSProperties, Ref } from "react";
import "./slider.css";

type Props = Omit<ComponentProps<"input">, "type" | "min" | "max" | "value"> & {
  min: number;
  max: number;
  value: number;
  railRef?: Ref<HTMLSpanElement>;
  railLabel?: string;
  projection?: { at: number; width: number };
};

// Keep the native control for drag, keyboard and assistive technology. Draw
// the rail only between the two positions the thumb's centre can reach.
export function Slider({
  min,
  max,
  value,
  railRef,
  railLabel,
  projection,
  children,
  ...input
}: Props) {
  const native = max > min ? (value - min) / (max - min) : 0;
  const fraction = projection?.at ?? native;
  const shift = projection && (fraction - native) * projection.width;
  const style = shift
    ? ({ "--thumb-shift": `translateX(${shift}px)` } as CSSProperties)
    : undefined;
  return (
    <span className="slider" style={style}>
      <span
        className="slider-rail"
        ref={railRef}
        role={railLabel ? "group" : undefined}
        aria-label={railLabel}
        aria-hidden={railLabel ? undefined : true}
      >
        <span style={{ width: fraction * 100 + "%" }} />
        {children}
      </span>
      <input {...input} type="range" min={min} max={max} value={value} />
    </span>
  );
}
