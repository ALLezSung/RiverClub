type Tick = {
  value: number;
  at: number;
  pixel: number;
  radius: number;
  label?: string;
};

// Cover at least eight more blinds or a called pot in the first third.
// Only stretch deep stacks. A logarithmic middle connects the fine grid
// to a linear last third, keeping large raises spread out as well.
export function raiseGrid(
  min: number,
  max: number,
  big: number,
  calledPot: number,
  width: number,
) {
  const span = max - min;
  const fine = Math.max(8 * big, calledPot);
  const linear = span <= 3 * fine;
  const coarse = fine + span / 3;
  const curve = Math.log(coarse / fine);

  function position(value: number) {
    const n = value - min;
    if (linear) return n / (span || 1);
    if (n <= fine) return n / (3 * fine);
    if (n < coarse) return (1 + Math.log(n / fine) / curve) / 3;
    return 1 - (max - value) / (3 * (span - coarse));
  }

  function amount(at: number) {
    if (linear) return min + at * span;
    if (at <= 1 / 3) return min + 3 * at * fine;
    if (at < 2 / 3) return min + fine * Math.exp((3 * at - 1) * curve);
    return max - 3 * (1 - at) * (span - coarse);
  }

  // Advance in screen space, including for stacks of millions of BB.
  // Choose absolute multiples of 1, 2 or 5 BB (or powers of ten thereof).
  const ticks: Tick[] = [];
  // Eight pixels leave room for two three-pixel magnets and a free
  // interval between them, including on the large-bet segment.
  const gap = 8 / Math.max(1, width);
  let previous = min;
  for (let at = gap; at < 1;) {
    const target = amount(at);
    const blinds = Math.max(1, (target - previous) / big);
    const scale = 10 ** Math.floor(Math.log10(blinds));
    const step =
      big * scale * ([1, 2, 5].find((n) => n * scale >= blinds) ?? 10);
    const value = Math.ceil(target / step) * step;
    if (value >= max) break;
    const mark = position(value);
    if (mark > 1 - gap / 2) break;
    const pixel = Math.round(mark * width);
    const spacing = pixel - (ticks.at(-1)?.pixel ?? 0);
    const radius = Math.min(3, Math.floor(spacing / 3));
    ticks.push({ value, at: mark, pixel, radius });
    previous = value;
    at = mark + gap;
  }

  // Label a few actual magnets across the rail. Keep long, deep-stack
  // amounts away from their neighbours and the numeric input.
  let edge = 0;
  const high = linear ? 0.8 : position(min + span / 2);
  for (const guide of [1 / 8, 1 / 3, 0.55, high]) {
    const tick = ticks.find((t) => Math.abs(t.at - guide) < 0.025);
    if (!tick) continue;
    const label = (tick.value / big).toLocaleString("en-US") + " BB";
    const half = label.length * 4;
    if (tick.pixel - half >= edge && tick.pixel + half <= width) {
      tick.label = label;
      edge = tick.pixel + half + 8;
    }
  }

  function snap(at: number) {
    if (at <= 0) return min;
    if (at >= 1) return max;
    const pixel = Math.round(at * width);
    const tick = ticks.find((t) => Math.abs(pixel - t.pixel) <= t.radius);
    return tick ? tick.value : Math.round(amount(at));
  }

  return { ticks, position, snap };
}
