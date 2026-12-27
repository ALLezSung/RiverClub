import { type KeyboardEvent, useMemo, useState } from "react";
import { type Rows, type Sample, pct, bb } from "./data";

const ranks = [..."AKQJT98765432"];
const hands = ranks.flatMap((a, i) =>
  ranks.map((b, j) => (i === j ? a + a : i < j ? a + b + "s" : b + a + "o")),
);
const metrics = [
  ["vpip", "主动入池率"],
  ["wins", "每手牌胜率"],
  ["mean", "平均收益"],
  ["total", "总收益"],
] as const;
type Metric = (typeof metrics)[number][0];
const steps: Record<string, number> = {
  ArrowUp: -ranks.length,
  ArrowDown: ranks.length,
  ArrowLeft: -1,
  ArrowRight: 1,
};

function isRate(mode: Metric) {
  return mode === "vpip" || mode === "wins";
}
function amount(row: Sample, mode: Metric) {
  // wins counts profitable hands. The denominator includes ties and folds.
  if (isRate(mode)) return row[mode] / row.n;
  return mode === "mean" ? row.bb / row.n : row.bb;
}
function detail(row: Sample | undefined, mode: Metric) {
  if (!row?.n) return "—";
  if (isRate(mode)) {
    const hits = row[mode];
    return hits == null ? "—" : `${pct(hits, row.n)} (${hits}/${row.n})`;
  }
  return bb(amount(row, mode));
}

function palette(rows: Rows, mode: Metric) {
  // Percentages always use 0–100%. Center each earnings scale at zero.
  const scale = isRate(mode)
    ? 1
    : Math.max(
        0.01,
        ...Object.values(rows).map((r) =>
          r.n ? Math.abs(amount(r, mode)) : 0,
        ),
      );
  return hands.map((code) => {
    const row = rows[code];
    if (!row?.n) return;
    const value = amount(row, mode);
    if (!Number.isFinite(value)) return;
    const intensity = isRate(mode) ? value : Math.sqrt(Math.abs(value) / scale);
    const end = value < 0 ? "--loss" : "--high";
    return `color-mix(in srgb, var(--low), var(${end}) ${intensity * 100}%)`;
  });
}

export function Heatmap({ rows }: { rows: Rows }) {
  const [mode, setMode] = useState<Metric>("vpip");
  const [current, select] = useState(
    () => Object.keys(rows).sort((a, b) => rows[b].n - rows[a].n)[0] || "AA",
  );
  const tones = useMemo(() => palette(rows, mode), [rows, mode]);
  const now = rows[current];
  const rate = isRate(mode);

  // A single Tab stop keeps the four mode buttons within keyboard reach.
  function navigate(event: KeyboardEvent<HTMLDivElement>) {
    const step = steps[event.key];
    if (!step) return;
    event.preventDefault();
    const start = hands.indexOf(current);
    const column = start % ranks.length;
    if ((step === -1 && !column) || (step === 1 && column === ranks.length - 1))
      return;
    const next = event.currentTarget.children[start + step];
    if (next instanceof HTMLElement) next.focus();
  }

  return (
    <section className="heatmap" data-mode={mode}>
      <div
        className="matrix"
        role="grid"
        aria-label="169 类起手牌"
        onKeyDown={navigate}
      >
        {hands.map((k, i) => (
          <div
            role="gridcell"
            tabIndex={current === k ? 0 : -1}
            aria-label={k}
            aria-selected={current === k}
            key={k}
            className={tones[i] ? "dealt" : "unseen"}
            onFocus={() => select(k)}
            onMouseEnter={() => select(k)}
            style={{ background: tones[i] }}
          >
            {k}
          </div>
        ))}
      </div>
      <div className="hand-detail">
        <div className="segmented">
          {metrics.map(([key, label]) => (
            <button
              key={key}
              aria-pressed={mode === key}
              onClick={() => setMode(key)}
            >
              {label}
            </button>
          ))}
        </div>
        <div className="gradient">
          <span>{rate ? "0%" : "亏损"}</span>
          <i className={rate ? "" : "money"} />
          <span>{rate ? "100%" : "盈利"}</span>
        </div>
        <strong>{current}</strong>
        <p>
          {current.length === 2
            ? "口袋对子"
            : current.endsWith("s")
              ? "同花"
              : "非同花"}{" "}
          · 收到 {now?.n || 0} 次
        </p>
        <dl>
          {metrics.map(([key, label]) => (
            <div key={key} className={mode === key ? "selected" : ""}>
              <dt>{label}</dt>
              <dd>{detail(now, key)}</dd>
            </div>
          ))}
        </dl>
      </div>
    </section>
  );
}
