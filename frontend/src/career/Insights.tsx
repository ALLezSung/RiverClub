import { useState } from "react";
import {
  BarChart3,
  Award,
  Coins,
  Spade,
  ArrowDownToLine,
  Trash2,
  Trophy,
} from "lucide-react";
import { avatar } from "../table/Scene";
import { fmt, streets } from "../types";
import { bb, Book, pct, Rows, Count, signed } from "./data";

const face = avatar(0);
function extreme(pair: Count | null) {
  return pair ? (
    <>
      {signed(pair[0])} <small>{bb(pair[1])}</small>
    </>
  ) : (
    "—"
  );
}
export function Overview({ book, clear }: { book: Book; clear: () => void }) {
  const t = book.totals;
  return (
    <div className="overview">
      <section className="profile-sign">
        <img src={face} alt="" />
        <div>
          <strong>你的牌桌记录</strong>
          <p>{book.portrait}</p>
        </div>
      </section>
      <section className="highlights">
        <div>
          <Trophy />
          <span>冠军次数</span>
          <b>{fmt(t.wins)}</b>
        </div>
        <div>
          <Spade />
          <span>实际参与手数</span>
          <b>{fmt(t.hands)}</b>
        </div>
        <div>
          <Coins />
          <span>累计净收益</span>
          <b>{bb(t.bb)}</b>
        </div>
      </section>
      <section className="grid-report">
        <div>
          <span>参赛次数</span>
          <b>{fmt(t.entries)}</b>
        </div>
        <div>
          <span>最大单手净盈利</span>
          <b className="positive">{extreme(t.profit)}</b>
        </div>
        <div>
          <span>完赛次数</span>
          <b>{fmt(t.finished)}</b>
        </div>
        <div>
          <span>最大单手净亏损</span>
          <b className="negative">{extreme(t.loss)}</b>
        </div>
        <div>
          <span>平均排名</span>
          <b>{t.finished ? (t.ranks / t.finished).toFixed(2) : "—"}</b>
        </div>
        <div>
          <span>最佳摊牌牌型</span>
          <b>{t.best || "—"}</b>
        </div>
      </section>
      <div className="book-actions">
        <small>统计只保存在本机。净收益按每手当时的大盲换算。</small>
        <a className="export" href="/api/career.csv" download>
          <ArrowDownToLine />
          导出 CSV
        </a>
        <button className="clear-stats" onClick={clear}>
          <Trash2 />
          清空统计
        </button>
      </div>
    </div>
  );
}

const groups = ["翻前", "翻后", "下注偏好", "位置与深度", "手牌与摊牌"];
function metric(key: string, [hit, count]: Count) {
  const avg = key.endsWith("尺度");
  const value = !count
    ? "—"
    : avg
      ? (hit / count).toFixed(2) + " BB"
      : key === "AF"
        ? (hit / count).toFixed(2)
        : pct(hit, count);
  return (
    <>
      <b>{value}</b>
      <small>
        {avg ? hit.toFixed(2) + " BB" : fmt(hit)} / {fmt(count)}
      </small>
    </>
  );
}
function Split({
  label,
  rows,
  order,
}: {
  label: string;
  rows: Rows;
  order?: string[];
}) {
  const names = order || Object.keys(rows);
  return (
    <section className="split">
      <h3>
        <BarChart3 />
        {label}
      </h3>
      <table>
        <thead>
          <tr>
            {["分组", "手数", "VPIP", "PFR", "净赢手数", "净收益"].map((k) => (
              <th key={k}>{k}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {names.map((k) => {
            const v = rows[k];
            return (
              <tr key={k}>
                <th>{k}</th>
                <td>{v?.n || 0}</td>
                <td>{v ? pct(v.vpip, v.n) : "—"}</td>
                <td>{v ? pct(v.pfr, v.n) : "—"}</td>
                <td>{v?.wins || 0}</td>
                <td>{v ? bb(v.bb) : "—"}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
      {!names.length && <p>暂无记录</p>}
    </section>
  );
}

function Standouts({ rows }: { rows: Rows }) {
  const cards = Object.keys(rows);
  return (
    <div className="standouts">
      {(
        [
          ["常入池", "vpip"],
          ["常加注", "pfr"],
          ["盈利较多", "bb"],
          ["亏损较多", "bb"],
        ] as const
      ).map(([label, field], i) => {
        const direction = i === 3 ? -1 : 1;
        const names = cards
          .filter((k) => direction * rows[k][field] > 0)
          .sort((a, b) => direction * (rows[b][field] - rows[a][field]))
          .slice(0, 3);
        return (
          <div key={label}>
            <strong>{label}</strong>
            {names.length ? (
              names.map((k) => (
                <span key={k}>
                  {k}{" "}
                  <b>
                    {field === "bb" ? bb(rows[k].bb) : rows[k][field] + " 次"}
                  </b>
                </span>
              ))
            ) : (
              <span>—</span>
            )}
          </div>
        );
      })}
    </div>
  );
}
export function Behavior({ book: b }: { book: Book }) {
  const [sub, set] = useState(0);
  const shown = b.sections[sub] || [];
  return (
    <section className="behavior">
      <p className="description">
        <Award />
        {b.portrait}
      </p>
      <div className="segmented">
        {groups.map((g, i) => (
          <button key={i} aria-pressed={sub === i} onClick={() => set(i)}>
            {g}
          </button>
        ))}
      </div>
      {sub < 3 && (
        <div className="metric-list">
          {shown.map((k) => (
            <div key={k}>
              <div>
                <strong>{k}</strong>
                <small>{b.definitions[k]}</small>
              </div>
              <div>{metric(k, b.metrics[k])}</div>
            </div>
          ))}
        </div>
      )}
      {sub === 2 && (
        <section className="split">
          <h3>
            <Coins />
            按街统计下注与加注次数
          </h3>
          <table>
            <thead>
              <tr>
                <th>阶段</th>
                <th>小注 · &lt;40%</th>
                <th>半池 · 40–&lt;75%</th>
                <th>满池 · 75–100%</th>
                <th>超池 · &gt;100%</th>
              </tr>
            </thead>
            <tbody>
              {b.sizes.map((row, i) => (
                <tr key={i}>
                  <th>{streets[i]}</th>
                  {row.map((n, j) => (
                    <td key={j}>{fmt(n)}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
          <small>按跟注后底池计算新增的加注部分。跟注和强制盲注不计。</small>
        </section>
      )}
      {sub === 3 && (
        <>
          <Split
            label="位置"
            rows={b.by_position}
            order={[
              "UTG",
              "UTG+1",
              "LJ",
              "HJ",
              "CO",
              "BTN",
              "SB",
              "BB",
              "HU-BTN",
              "HU-BB",
            ]}
          />
          <Split
            label="有效筹码 · BB（边界归较低档）"
            rows={b.by_depth}
            order={["≤10", "10–20", "20–40", "40–80", "80–150", ">150"]}
          />
          <Split
            label="实际参与人数"
            rows={b.by_size}
            order={["2", "3", "4", "5", "6", "7", "8"]}
          />
        </>
      )}
      {sub === 4 && (
        <>
          <Standouts rows={b.cards} />
          <Split
            label="起手牌类型"
            rows={b.category}
            order={["口袋对子", "同花连张", "非同花高牌", "其他"]}
          />
          <Split
            label="摊牌表现"
            rows={b.made}
            order={[
              "高牌",
              "一对",
              "两对",
              "三条",
              "顺子",
              "同花",
              "葫芦",
              "四条",
              "同花顺",
              "皇家同花顺",
            ]}
          />
        </>
      )}
    </section>
  );
}
