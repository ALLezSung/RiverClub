// Select the smallest familiar BB interval with readable marks on this rail.
export function raiseGrid(
  min: number,
  max: number,
  big: number,
  width: number,
) {
  const span = max - min;
  const chipsPerPixel = span / Math.max(width, 1);
  const target = Math.max(1, (12 * chipsPerPixel) / big);
  const scale = 10 ** Math.floor(Math.log10(target));
  const step = big * scale * ([1, 2, 5].find((n) => n * scale >= target) ?? 10);
  const radius = Math.min(4 * chipsPerPixel, step * 0.3);
  const ticks: number[] = [];
  for (let v = (Math.floor(min / step) + 1) * step; v < max; v += step) {
    ticks.push(((v - min) * 100) / span);
  }

  function snap(raw: number) {
    // Keep exact endpoints and never pull an interior bet into all-in.
    const nearest = Math.round(raw / step) * step;
    return raw > min &&
      raw < max &&
      nearest > min &&
      nearest < max &&
      Math.abs(nearest - raw) <= radius
      ? nearest
      : raw;
  }

  return { step, ticks, snap };
}
