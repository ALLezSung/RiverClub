import React, { useState, useEffect } from "react";
import {
  Trophy,
  ChevronsRight,
  Eye,
  House,
  ChevronRight,
  X,
  Coins,
  Timer,
} from "lucide-react";
import { Game, State, fmt, streets, modes } from "../types";
import type { PlayFn } from "../main";
import { avatar, ImageCard, Scene } from "./Scene";

const icons = Array.from({ length: 8 }, (_, i) => avatar(i));
const spots: Record<number, number[][]> = {
  2: [[50, 4]],
  3: [
    [29, 5],
    [71, 5],
  ],
  4: [
    [12, 29],
    [50, 4],
    [88, 29],
  ],
  5: [
    [9, 44],
    [34, 4],
    [66, 4],
    [91, 44],
  ],
  6: [
    [9, 45],
    [23, 7],
    [50, 3],
    [77, 7],
    [91, 45],
  ],
  7: [
    [10, 67],
    [12, 25],
    [36, 3],
    [64, 3],
    [88, 25],
    [90, 67],
  ],
  8: [
    [9, 68],
    [10, 29],
    [24, 5],
    [50, 2],
    [76, 5],
    [90, 29],
    [91, 68],
  ],
};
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
  const g = s.game!,
    me = g.seats[0],
    actor = g.actor,
    hero = actor === 0;
  const [seen, hide] = useState(false);
  const [details, show] = useState(false);
  const isOut = !!me.rank && !s.spectate && !g.over;
  const winners = g.seats.filter((v) => v.won);
  const cap = g.interval ? g.interval - ((g.hand - 1) % g.interval) : 0;
  useEffect(() => {
    hide(false);
    show(false);
  }, [g.hand]);
  return (
    <>
      <main className="arena">
        <div className="table">
          <Scene g={g} />
          <div className="pot">
            <Coins size={18} /> {fmt(g.pot)}
          </div>
          <div className="slots">
            {Array.from({ length: 5 }, (_, i) => (
              <i key={i} className={g.board[i] ? "filled" : ""} />
            ))}
          </div>
          <div className="tablelegend">♠ RIVER CLUB ♠</div>
          <div className="street">
            {g.done ? "本手结束" : streets[g.street]} · {g.nbet}/5 BET
          </div>
          {g.seats.map((v, i) => {
            const [x, y] = i ? spots[g.seats.length][i - 1] : [30, 93];
            const turn = actor === i,
              out = v.rank > 0;
            const event = g.events[g.events.length - 1];
            const paying =
              !g.done &&
              event?.[1] === i &&
              !["Fold", "Check", "BB", "SB"].includes(event[2]);
            return (
              <React.Fragment key={i}>
                {(paying || v.won > 0) && (
                  <span
                    className={"flight " + (v.won ? "payoff" : "")}
                    key={g.hand + "_" + g.events.length}
                    style={
                      { "--x": x + "%", "--y": y + "%" } as React.CSSProperties
                    }
                  >
                    <i />
                    <i />
                    <i />
                  </span>
                )}
                <div
                  className={
                    "seat " +
                    (turn ? "active " : "") +
                    (out ? "out " : v.folded ? "fold " : "") +
                    (i ? "" : "self ") +
                    (v.won ? "win" : "")
                  }
                  style={{ left: x + "%", top: y + "%" }}
                >
                  {i > 0 && v.playing && !v.folded && (
                    <div className={"backs " + (v.hole.length ? "shown" : "")}>
                      <ImageCard code={v.hole[0]} />
                      <ImageCard code={v.hole[1]} />
                    </div>
                  )}
                  <div className="identity">
                    <img className="avatar" src={icons[i]} alt="" />
                    <div>
                      <strong>
                        {v.name}
                        <small>{i === 0 ? "YOU" : modes[v.mode]}</small>
                      </strong>
                      <b>{out ? "淘汰 · #" + v.rank : fmt(v.chips)}</b>
                    </div>
                  </div>
                  <div className="act">
                    {v.won
                      ? "+" + fmt(v.won) + " " + v.label
                      : out
                        ? "OUT"
                        : turn
                          ? hero
                            ? "轮到你了"
                            : "思考中…"
                          : (v.action || "等待") +
                            (v.bet && !v.folded ? " " + fmt(v.bet) : "")}
                  </div>
                  {i === g.dealer && <i className="pos">D</i>}
                  {(i === g.bb || i === g.sb) && (
                    <i className="pos blind">{i === g.sb ? "SB" : "BB"}</i>
                  )}
                </div>
              </React.Fragment>
            );
          })}
          <div key={g.hand} className={"hole " + (me.folded ? "fold" : "")}>
            {me.hole.map((c) => (
              <ImageCard key={c} code={c} />
            ))}
          </div>
          <div className="status">
            {g.done
              ? winners.map((v) => v.name + " +" + fmt(v.won)).join(" · ")
              : s.fast
                ? "快速结算中…"
                : hero
                  ? "请选择行动"
                  : g.seats[actor!].name + " 行动中"}
          </div>
        </div>
        <div className="sideinfo">
          <span>LV.{g.level}</span>
          {cap ? "距升盲 " + cap + " 手" : "固定盲注"}
        </div>
        <button className="log" onClick={() => show(true)}>
          行动记录
        </button>
      </main>
      <div className="bar">
        {g.over ? (
          <>
            <strong>
              <Trophy /> {g.seats.find((v) => !v.rank)?.name} 获胜
            </strong>
            <button onClick={() => hide(false)}>最终排名</button>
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
              {winners
                .map(
                  (v) =>
                    v.name + " " + (v.label || "赢得底池") + " +" + fmt(v.won),
                )
                .join("　")}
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
      {details && (
        <div className="shade">
          <article>
            <h2>
              第 {g.hand} 手
              <button className="icon" onClick={() => show(false)}>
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
              {g.pots.map((p, i) => (
                <p key={i}>
                  {i ? "边池 " + i : "主池"} · {fmt(p.amount)} →{" "}
                  {p.winners.map((w) => g.seats[w].name).join(" / ")}
                </p>
              ))}
            </div>
          </article>
        </div>
      )}
      {(g.over || isOut) && !seen && (
        <div className="shade">
          <article className="end">
            <h2>
              <Trophy />
              {g.over ? "比赛结束" : "本局出局"}
              <button className="icon" onClick={() => hide(true)}>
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
                    <small>{modes[v.mode]}</small>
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
            <button className="wide" onClick={returnMenu}>
              <House />
              返回主菜单
            </button>
          </article>
        </div>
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
        <div className="shade">
          <article>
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
        </div>
      )}
    </>
  );
}
