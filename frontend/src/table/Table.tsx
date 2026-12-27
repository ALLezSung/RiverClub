import { useState, useEffect } from "react";
import {
  Trophy,
  Star,
  ChevronsRight,
  Eye,
  House,
  ChevronRight,
  X,
  Timer,
} from "lucide-react";
import { ModalLayer } from "../ui/Dialog";
import { SeatInfo } from "./SeatInfo";
import { Game, State, fmt, streets } from "../types";
import type { PlayFn } from "../types";
import { Surface } from "./Surface";
import { useTheatre } from "../media/useTheatre";
import { mixer } from "../media/mixer";
export function Table({
  s,
  play,
  busy,
  returnMenu,
}: {
  s: State;
  play: PlayFn;
  busy: boolean;
  returnMenu: () => void;
}) {
  const {
    rail,
    skip,
    skipRunout,
    playing,
    best,
    pool,
    view: g,
    settling,
  } = useTheatre(s);
  const me = g.seats[0],
    actor = g.actor,
    hero = actor === 0;
  const [seen, hide] = useState(false);
  const [info, inspect] = useState(0);
  const [details, show] = useState(false);
  const isOut = !!me.rank && !s.spectate && !g.over;
  const ranking = (g.over || isOut) && !seen && !playing;
  // A pending inspector belongs to a public decision point. Do not carry
  // it through payout or into a newly dealt hand.
  useEffect(() => {
    if (settling || ranking) inspect(0);
  }, [settling, ranking]);
  const duel =
    g.seats.length > 2 && g.seats.filter((v) => !v.rank).length === 2;
  useEffect(() => {
    mixer.visit({
      scene: ranking && g.over ? "podium" : "velvet",
      duel: duel && !g.over,
      suspense: g.runout,
    });
  }, [ranking, g.over, duel, g.runout]);
  const star =
    g.done && (!s.fast || g.over) ? (
      <button
        className={"star " + (s.starred ? "kept" : "")}
        disabled={busy || s.starred}
        onClick={() => play("star")}
      >
        <Star fill={s.starred ? "currentColor" : "none"} />
        {s.starred ? "已收藏" : "收藏本手"}
      </button>
    ) : null;
  const winners = g.seats.filter((v) => v.won);
  const cap = g.interval ? g.interval - ((g.hand - 1) % g.interval) : 0;
  useEffect(() => {
    hide(false);
    show(false);
    inspect(0);
  }, [g.hand]);
  return (
    <>
      <main className="arena">
        <Surface
          g={g}
          fast={s.fast}
          inspect={inspect}
          best={best}
          pool={pool}
          settling={settling}
        >
          <div ref={rail} className="rail" aria-hidden="true" />
        </Surface>
        <div className="sideinfo">
          <span>LV.{g.level}</span>
          {cap ? "距升盲 " + cap + " 手" : "固定盲注"}
        </div>
        <button className="log" onClick={() => show(true)}>
          行动记录
        </button>
      </main>
      <div className="bar" inert={ranking}>
        {!ranking && star}
        {g.done && playing && (
          <button onClick={skip}>
            跳过演出
            <ChevronsRight />
          </button>
        )}
        {g.runout ? (
          <>
            <strong>
              提前摊牌 · {streets[g.street]} ·{" "}
              {g.equity?.exact ? "精确" : "估算"}底池份额
            </strong>
            <button
              disabled={busy}
              onClick={() => skipRunout(() => play("skip", { hand: g.hand }))}
            >
              跳过演出
              <ChevronsRight />
            </button>
          </>
        ) : settling ? (
          <strong>
            {pool === undefined
              ? "摊牌中…"
              : "正在分配第 " + (pool + 1) + " 个底池"}
          </strong>
        ) : g.over ? (
          <>
            <strong>
              <Trophy /> {g.seats.find((v) => !v.rank)?.name} 获胜
            </strong>
            <button
              onClick={() => {
                skip();
                hide(false);
              }}
            >
              最终排名
            </button>
            <button onClick={returnMenu}>返回主菜单</button>
          </>
        ) : isOut ? (
          <button className="gold" onClick={() => hide(false)}>
            查看名次
          </button>
        ) : s.spectate ? (
          <>
            <b>{s.fast ? "快速结算中…" : "观战中"}</b>
            {!s.fast && <button onClick={() => play("fast")}>快速结算</button>}
            <button onClick={returnMenu}>回到主菜单</button>
          </>
        ) : g.done ? (
          <>
            <strong className="result">
              {winners.length > 2 ? (
                <span
                  title={winners
                    .map((v) => v.name + " +" + fmt(v.won))
                    .join(" · ")}
                >
                  {winners.length} 人分得筹码 · {g.pots.length} 个底池
                  {me.playing &&
                    "　你的净收益 " +
                      (me.won > me.paid ? "+" : "") +
                      fmt(me.won - me.paid)}
                </span>
              ) : (
                winners
                  .map(
                    (v) =>
                      v.name +
                      " " +
                      (v.label || "赢得底池") +
                      " +" +
                      fmt(v.won),
                  )
                  .join("　") || "无人跟注，退回大盲"
              )}
            </strong>
            <button
              onClick={() => play("next")}
              disabled={busy}
              className="gold"
            >
              下一手
              <ChevronRight />
            </button>
          </>
        ) : hero ? (
          <Controls key={s.version} g={g} play={play} busy={busy} />
        ) : (
          <div className="waiting">
            <Timer />
            {s.notice || "等待 " + g.seats[actor!].name + " 行动"}
            <em>···</em>
          </div>
        )}
      </div>
      {info > 0 && !settling && !ranking && (
        <SeatInfo key={info} index={info} s={s} close={() => inspect(0)} />
      )}
      {details && (
        <ModalLayer close={() => show(false)}>
          <article role="dialog" aria-modal="true" aria-label="行动记录">
            <h2>
              第 {g.hand} 手
              <button
                aria-label="关闭行动记录"
                className="icon"
                onClick={() => show(false)}
              >
                <X />
              </button>
            </h2>
            <div className="history">
              {g.events.map(([st, i, a, n], k) => (
                <div key={k}>
                  <small>{streets[st]}</small>
                  <b>{g.seats[i].name}</b>
                  <span>
                    {a} {a === "Fold" || a === "Check" ? "" : fmt(n)}
                  </span>
                </div>
              ))}
              {g.done &&
                g.pots.map(
                  (p, i) =>
                    p.winners.length > 0 && (
                      <p key={i}>
                        {i ? "边池 " + i : "主池"} · {fmt(p.amount)} →{" "}
                        {p.winners.map((w) => g.seats[w].name).join(" / ")}
                      </p>
                    ),
                )}
            </div>
          </article>
        </ModalLayer>
      )}
      {ranking && (
        <ModalLayer close={() => hide(true)}>
          <article className="end" role="dialog" aria-modal="true">
            <h2>
              <Trophy />
              {g.over ? "比赛结束" : "本局出局"}
              <button
                aria-label="关闭排名"
                className="icon"
                onClick={() => hide(true)}
              >
                <X />
              </button>
            </h2>
            <center>
              <h1>{!me.rank ? "你赢得了冠军！" : "最终排名 #" + me.rank}</h1>
              <p>
                第 {g.hand} 手 · {g.seats.length} 人桌
              </p>
            </center>
            {g.over &&
              g.seats
                .slice()
                .sort((a, b) => a.rank - b.rank)
                .map((v) => (
                  <div className="ranking" key={v.name}>
                    <span>#{v.rank || 1}</span>
                    {v.name}
                    <small>{v.name === "你" ? "YOU" : ""}</small>
                  </div>
                ))}
            {isOut && (
              <div className="buttons">
                <button onClick={() => play("watch")}>
                  <Eye />
                  继续观战
                </button>
                <button className="gold" onClick={() => play("fast")}>
                  <ChevronsRight />
                  快速结算
                </button>
              </div>
            )}
            {star}
            <button className="wide" onClick={returnMenu}>
              <House />
              返回主菜单
            </button>
          </article>
        </ModalLayer>
      )}
    </>
  );
}

function Controls({ g, play, busy }: { g: Game; play: PlayFn; busy: boolean }) {
  const l = g.legal,
    min = l.minimum || 0,
    max = l.maximum;
  const [to, change] = useState(min),
    [ask, confirm] = useState(false);
  const action = (a: string) =>
    play("act", { action: a, to: a === "raise" ? to : 0 });
  const amount = (f: number) =>
    Math.min(max, Math.max(min, g.top + Math.round((g.pot + l.call) * f)));
  const inputOK = Number.isInteger(to) && to >= min && to <= max;
  return (
    <>
      <div className="moves">
        {l.fold && (
          <button
            disabled={busy}
            className="red"
            onClick={() => action("fold")}
          >
            Fold<small>弃牌</small>
          </button>
        )}
        {l.check ? (
          <button
            className="mint"
            disabled={busy}
            onClick={() => action("check")}
          >
            Check<small>过牌</small>
          </button>
        ) : (
          l.call < g.seats[0].chips && (
            <button
              className="mint"
              disabled={busy}
              onClick={() => action("call")}
            >
              Call<small>{fmt(l.call)}</small>
            </button>
          )
        )}
      </div>
      {min > 0 && (
        <>
          <div className="amount">
            <div>
              {[
                ["MIN", min],
                ["½ POT", amount(0.5)],
                ["¾ POT", amount(0.75)],
                ["POT", amount(1)],
                ["MAX", max],
              ].map(([k, v]) => (
                <button
                  key={k}
                  onClick={() => change(+v)}
                  title={"加到 " + fmt(+v)}
                >
                  {k}
                </button>
              ))}
            </div>
            <div>
              <input
                aria-label="下注滑块"
                type="range"
                min={min}
                max={max}
                value={to}
                onChange={(e) => change(+e.target.value)}
              />
              <input
                aria-label="目标总额"
                type="number"
                min={min}
                max={max}
                value={to || ""}
                onChange={(e) => change(+e.target.value)}
              />
            </div>
          </div>
          <button
            className="gold move"
            disabled={!inputOK || busy}
            onClick={() => (to === max ? confirm(true) : action("raise"))}
          >
            {g.top ? "Raise" : "Bet"}
            <small>
              {inputOK ? "投入 " + fmt(to - g.seats[0].bet) : "无效金额"}
            </small>
          </button>
        </>
      )}
      {l.allin && (
        <button
          disabled={busy}
          className="move all"
          onClick={() => confirm(true)}
        >
          All in<small>{fmt(g.seats[0].chips)}</small>
        </button>
      )}
      {ask && (
        <ModalLayer close={() => confirm(false)} busy={busy}>
          <article role="alertdialog" aria-modal="true" aria-label="确定全下？">
            <h2>确定全下？</h2>
            <p>将投入剩余的 {fmt(g.seats[0].chips)} 筹码。</p>
            <div className="buttons">
              <button onClick={() => confirm(false)}>取消</button>
              <button
                disabled={busy}
                className="red"
                onClick={() => action("allin")}
              >
                确认全下
              </button>
            </div>
          </article>
        </ModalLayer>
      )}
    </>
  );
}
