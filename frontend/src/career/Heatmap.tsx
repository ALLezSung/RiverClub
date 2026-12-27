import { useState } from "react";
import { Rows, pct, bb } from "./data";
const ranks = [..."AKQJT98765432"];
const hands = ranks.flatMap((a, i) =>
  ranks.map((b, j) => (i === j ? a + a : i < j ? a + b + "s" : b + a + "o")),
);
const labels = ["主动入池率", "平均收益", "总收益"];
export function Heatmap({ rows }: { rows: Rows }) {
  const [mode, set] = useState(0);
  const [hover, over] = useState("");
  function amount(code: string) {
    const r = rows[code];
    return !r ? 0 : mode === 0 ? r.vpip / r.n : mode === 1 ? r.bb / r.n : r.bb;
  }
  const scale = mode
    ? Math.max(0.01, ...Object.keys(rows).map((k) => Math.abs(amount(k))))
    : 1;
  function tone(k: string) {
    if (!rows[k]) return;
    const x = amount(k) / scale;
    return (
      "hsl(" +
      (mode === 0 ? 258 : x < 0 ? 344 : 164) +
      " 53% " +
      (20 + 32 * Math.sqrt(Math.abs(x))) +
      "%)"
    );
  }
  const current =
    hover || Object.keys(rows).sort((a, b) => rows[b].n - rows[a].n)[0] || "AA";
  const now = rows[current];
  return (
    <section className="heatmap">
      <div
        className="matrix"
        role="grid"
        aria-label="169 类起手牌"
        onMouseLeave={() => over("")}
      >
        {hands.map((k) => (
          <div
            role="gridcell"
            tabIndex={0}
            aria-label={k}
            key={k}
            className={
              (rows[k] ? "dealt" : "unseen") + (current === k ? " current" : "")
            }
            onFocus={() => over(k)}
            onMouseEnter={() => over(k)}
            style={{ background: tone(k) }}
          >
            {k}
          </div>
        ))}
      </div>
      <div className="hand-detail">
        <div className="segmented">
          {labels.map((label, i) => (
            <button key={i} aria-pressed={mode === i} onClick={() => set(i)}>
              {label}
            </button>
          ))}
        </div>
        <div className="gradient">
          <span>{mode ? "亏损" : "0%"}</span>
          <i className={mode ? "money" : ""} />
          <span>{mode ? "盈利" : "100%"}</span>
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
          {labels.map((label, i) => (
            <div key={i}>
              <dt>{label}</dt>
              <dd>
                {!now
                  ? "—"
                  : i === 0
                    ? pct(now.vpip, now.n) + " (" + now.vpip + "/" + now.n + ")"
                    : bb(i === 1 ? now.bb / now.n : now.bb)}
              </dd>
            </div>
          ))}
        </dl>
        <small>
          上三角为同花 s，下三角为非同花
          o。灰格表示尚未发到。悬停查看次数与结果。
        </small>
      </div>
    </section>
  );
}
