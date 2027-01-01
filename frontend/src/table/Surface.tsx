import { Fragment } from "react";
import type { Payout } from "../media/choreography";
import { fmt, Game, streets } from "../types";
import { avatar, ImageCard, Scene } from "./Scene";
import { knockoutAvatar } from "./art";
import { Chips } from "./Chips";
import "./surface.css";

const icons = Array.from({ length: 8 }, (_, i) => avatar(i));
const knockedOut = knockoutAvatar();
const infoBadge = (
  <svg viewBox="0 0 16 16" shapeRendering="crispEdges" aria-hidden="true">
    <path fill="#17102d" d="M3 1h10v1h2v2h1v9h-1v2h-2v1H3v-1H1v-2H0V4h1V2h2z" />
    <path
      fill="#8871ad"
      d="M3 1h10v1h1v1h1v10h-1v1h-1v1H3v-1H2v-1H1V3h1V2h1z"
    />
    <path
      fill="currentColor"
      d="M3 1h10v1h1v1h1v8h-1v1h-1v1H3v-1H2v-1H1V3h1V2h1z"
    />
    <path fill="#fff5ed" d="M3 1h10v1H3zM2 2h1v1H2z" />
    <path fill="#24193b" d="M7 3h2v2H7zM5 6h4v4h2v1H5v-1h2V7H5z" />
  </svg>
);
const spots: Record<number, number[][]> = {
  2: [[50, 4.5]],
  3: [
    [29, 5],
    [71, 5],
  ],
  4: [
    [7, 31],
    [50, 4.5],
    [93, 31],
  ],
  5: [
    [7, 45],
    [34, 5],
    [66, 5],
    [93, 45],
  ],
  6: [
    [7, 45],
    [23, 6],
    [50, 4.5],
    [77, 6],
    [93, 45],
  ],
  7: [
    [7, 68],
    [7, 27],
    [36, 5],
    [64, 5],
    [93, 27],
    [93, 68],
  ],
  8: [
    [7, 68],
    [7, 30],
    [24, 5],
    [50, 4.5],
    [76, 5],
    [93, 30],
    [93, 68],
  ],
};
export function seatPoint(n: number, i: number) {
  return i ? spots[n][i - 1] : [31, 93];
}
export function wager(n: number, i: number) {
  const [x, y] = seatPoint(n, i);
  if (!i) return { point: [30, 77] };
  if (y < 12) return { point: [x, y + 13.5] };
  // A lone side seat has space below it. For stacked seats, keep the
  // chips on the seat side and let longer amounts grow towards the felt.
  const side = x < 50 ? "left" : "right";
  if (y === 45) return { point: [x < 50 ? 10.75 : 89.25, 59], side };
  const inset = y < 40 ? 17.4 : 16.35;
  return {
    point: [x < 50 ? inset : 100 - inset, y < 40 ? 32 : 66],
    side,
    edge: side,
  };
}
function at([x, y]: number[]) {
  return { left: x + "%", top: y + "%" };
}

export function Surface({
  g,
  layoutOnly = false,
  fast = false,
  inspect,
  best = [],
  payout,
  settling = false,
  omni,
  children,
}: {
  g: Game;
  layoutOnly?: boolean;
  fast?: boolean;
  inspect?: (i: number) => void;
  best?: string[];
  payout?: Payout;
  settling?: boolean;
  omni?: boolean;
  children?: React.ReactNode;
}) {
  const me = g.seats[0];
  const count = g.seats.length;
  // An unseen rewind still has a known opening layout. Avoid presenting
  // opening balances, bets or actions as if they belong to the target step.
  const board = layoutOnly ? [] : g.board;
  const pools = layoutOnly
    ? []
    : g.pots.length
      ? g.pots
      : [{ amount: g.pot, winners: [] }];
  const winners = g.seats.filter((v) => v.won);
  const pool = payout?.pool;
  const current = pools.length > 1 ? payout : undefined;
  return (
    <div className="table" data-hand={g.hand} data-payout={current?.phase}>
      <Scene />
      <div
        className={"pools" + (pools.length > 3 ? " compact" : "")}
        role="list"
      >
        {pools.map((pot, j) => (
          <div
            key={j}
            className={
              "pot" +
              (pool === j
                ? " awarding"
                : current && j < current.pool
                  ? " paid"
                  : "")
            }
            aria-current={pool === j ? "step" : undefined}
            role="listitem"
            data-pool={j}
          >
            <Chips amount={pot.amount} />
            <div>
              <small>{j ? "边池 " + j : "主池"}</small>
              <b>{fmt(pot.amount)}</b>
            </div>
          </div>
        ))}
      </div>
      <div className="slots" role="group" aria-label="公共牌">
        {Array.from({ length: 5 }, (_, i) => (
          <i key={i} className={board[i] ? "filled" : ""}>
            {board[i] && (
              <ImageCard code={board[i]} best={best.includes(board[i])} />
            )}
          </i>
        ))}
      </div>
      <div className="tablelegend">
        <span>♠</span> RIVER CLUB
      </div>
      <div className="street">
        {layoutOnly
          ? ""
          : g.runout
            ? (g.equity?.exact ? "精确权益" : "估算权益") +
              " · " +
              streets[g.street]
            : settling
              ? pool === undefined
                ? "公开底牌"
                : "分配底池"
              : g.done
                ? (g.show ? "摊牌结束" : "本手结束") +
                  (g.pots.length > 1 ? " · " + g.pots.length + " 个底池" : "")
                : streets[g.street]}
      </div>
      {g.seats.map((v, i) => {
        const turn = !layoutOnly && g.actor === i,
          bet = wager(count, i),
          out = !layoutOnly && v.rank > 0,
          absent = v.rank < 0,
          hole = layoutOnly ? [] : v.hole,
          equity = g.equity?.shares[i],
          share = current?.awards.find((a) => a.seat === i),
          previous = !!current && !share && v.won > 0,
          amount = share?.amount ?? v.won;
        return (
          <Fragment key={i}>
            {!layoutOnly && !!v.bet && !g.done && (
              <div
                className="wager"
                data-bet={i}
                data-side={bet.side}
                data-edge={bet.edge}
                style={at(bet.point)}
              >
                <Chips kind="bet" amount={v.bet} />
                <b>{fmt(v.bet)}</b>
              </div>
            )}
            <div
              className={[
                "seat",
                turn && "active",
                absent ? "absent" : out ? "out" : v.folded && "fold",
                i === 0 && "self",
                !layoutOnly && v.won > 0 && (previous ? "paid" : "win"),
                share &&
                  (current?.phase === "landed" ? "credited" : "receiving"),
              ]
                .filter(Boolean)
                .join(" ")}
              style={at(seatPoint(count, i))}
              data-seat={i}
            >
              {i > 0 && v.playing && (!v.folded || !!omni) && (
                <div className={"backs " + (hole.length ? "shown" : "")}>
                  {[0, 1].map((k) => (
                    <ImageCard
                      key={k}
                      code={hole[k]}
                      best={!!v.won && best.includes(hole[k])}
                    />
                  ))}
                </div>
              )}
              <div className="identity">
                <img
                  className="avatar"
                  src={out ? knockedOut : icons[i]}
                  alt=""
                />
                <div>
                  <strong>
                    {v.name}
                    {i === 0 ? (
                      <small>YOU</small>
                    ) : inspect ? (
                      <button
                        type="button"
                        className="info"
                        disabled={settling}
                        aria-label={"查看 " + v.name + " 的详情"}
                        onClick={() => inspect?.(i)}
                      >
                        {infoBadge}
                      </button>
                    ) : null}
                  </strong>
                  <b>
                    {layoutOnly
                      ? "—"
                      : absent
                        ? "未参与"
                        : out
                          ? "淘汰 · #" + v.rank
                          : fmt(v.chips)}
                  </b>
                </div>
              </div>

              <div
                className={
                  "act" +
                  (amount >= 10000000 && v.label.length > 2 ? " condensed" : "")
                }
              >
                {layoutOnly ? (
                  "—"
                ) : equity !== undefined ? (
                  <span
                    className="equity"
                    style={{ backgroundSize: equity * 100 + "% 100%" }}
                  >
                    {g.equity?.main ? "主池权益" : "权益"}{" "}
                    {(equity * 100).toFixed(1)}%
                  </span>
                ) : previous ? (
                  "已获 +" + fmt(v.won)
                ) : amount ? (
                  "+" + fmt(amount) + " " + v.label
                ) : v.label && !v.folded && g.show ? (
                  v.label
                ) : absent ? (
                  "—"
                ) : out ? (
                  <span className="departed">OUT</span>
                ) : turn ? (
                  i ? (
                    "思考中…"
                  ) : (
                    "轮到你了"
                  )
                ) : (
                  v.action || "等待"
                )}
              </div>
              {i === g.dealer && <i className="pos">D</i>}
              {(i === g.sb || i === g.bb) && (
                <i className="pos blind">{i === g.sb ? "SB" : "BB"}</i>
              )}
              {!layoutOnly && !v.rank && v.chips > 0 && (
                <Chips kind="stack" amount={v.chips} />
              )}
            </div>
          </Fragment>
        );
      })}
      <div className={"hole " + (me.folded ? "fold" : "")}>
        {me.hole.map((c) => (
          <ImageCard key={c} code={c} best={!!me.won && best.includes(c)} />
        ))}
      </div>
      <div className="status">
        {layoutOnly
          ? ""
          : current
            ? (current.pool ? "边池 " + current.pool : "主池") +
              " · " +
              (current.pool + 1) +
              " / " +
              pools.length
            : settling && pool === undefined
              ? "摊牌中…"
              : g.done
                ? winners.length > 1
                  ? winners.length + " 人分得筹码"
                  : winners
                      .map((v) => v.name + " +" + fmt(v.won))
                      .join(" · ") || "无人跟注 · 退回大盲"
                : fast
                  ? "快速结算中…"
                  : g.actor === null
                    ? "摊牌"
                    : g.actor === 0
                      ? inspect
                        ? "请选择行动"
                        : "你的行动点"
                      : g.seats[g.actor].name + " 行动中"}
      </div>
      {children}
    </div>
  );
}
