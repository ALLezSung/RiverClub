import { useState, useEffect, useRef } from "react";
import {
  Star,
  ChevronsRight,
  Eye,
  House,
  ChevronRight,
  X,
  Timer,
} from "lucide-react";
import { ModalLayer } from "../ui/Dialog";
import { RaiseAmount } from "./RaiseAmount";
import { IconButton } from "../ui/IconButton";
import { PixelCup, Standings } from "../ui/Standings";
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
    payout,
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
  useEffect(() => {
    if (g.over && playing) mixer.prepare("podium");
  }, [g.over, playing]);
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
  const paid = payout
    ? g.pots
        .slice(0, payout.pool + Number(payout.phase === "landed"))
        .reduce((sum, pot) => sum + pot.amount, 0)
    : 0;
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
          payout={payout}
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
            <strong>提前摊牌 · {streets[g.street]}</strong>
            <button
              disabled={busy}
              onClick={() => skipRunout(() => play("skip", { hand: g.hand }))}
            >
              跳过演出
              <ChevronsRight />
            </button>
          </>
        ) : settling ? (
          <strong className="payout-total">
            {payout ? "已派发 " + fmt(paid) + " / " + fmt(g.pot) : "摊牌中…"}
          </strong>
        ) : g.over ? (
          <>
            <strong>
              <PixelCup rank={1} /> {g.seats.find((v) => !v.rank)?.name} 获胜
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
              <IconButton title="关闭行动记录" onClick={() => show(false)}>
                <X />
              </IconButton>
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
              <PixelCup rank={me.rank || 1} />
              {g.over ? "比赛结束" : "本局出局"}
              <IconButton title="关闭排名" onClick={() => hide(true)}>
                <X />
              </IconButton>
            </h2>
            <Standings hand={g.hand} seats={g.seats} final={g.over} />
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
            {(s.save_error || !s.saved_current) && (
              <button
                className="wide"
                disabled={busy || s.saving}
                onClick={() => play("save")}
              >
                手动保存
              </button>
            )}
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

type Wager = "raise" | "allin";

function Controls({ g, play, busy }: { g: Game; play: PlayFn; busy: boolean }) {
  const l = g.legal,
    min = l.minimum || 0,
    max = l.maximum;
  const [to, change] = useState(min);
  const [armed, arm] = useState<Wager | null>(null);
  const press = useRef<Wager | "space" | null>(null);
  const action = (a: string) =>
    play("act", { action: a, to: a === "raise" ? to : 0 });
  const inputOK = Number.isInteger(to) && to >= min && to <= max;
  function cancel() {
    press.current = null;
    arm(null);
  }
  useEffect(() => {
    if (busy) return cancel();
    window.addEventListener("blur", cancel);
    document.addEventListener("visibilitychange", cancel);
    return () => {
      window.removeEventListener("blur", cancel);
      document.removeEventListener("visibilitychange", cancel);
    };
  }, [busy]);

  // Confirm only on the same button, at this decision and amount.
  function wager(source: Wager) {
    const direct = source === "allin";
    const confirming = armed === source;
    const chips = fmt(g.seats[0].chips);
    const label = direct ? "All in" : g.top ? "Raise" : "Bet";
    return (
      <button
        className={direct ? "move all" : "move gold"}
        disabled={busy || (!direct && !inputOK)}
        data-confirming={confirming || undefined}
        aria-label={confirming ? "确认全下" : undefined}
        aria-description={
          confirming ? `投入 ${chips} 筹码，Esc 取消` : undefined
        }
        onPointerDown={(e) => {
          if (e.isPrimary && e.button === 0) press.current = source;
        }}
        onPointerCancel={cancel}
        onMouseDown={(e) => {
          // WebKit blurs even the same button on a second click or after Esc.
          if (e.button === 0 && e.currentTarget === document.activeElement)
            e.preventDefault();
        }}
        onBlur={() => {
          // Moving to the other wager already started its pointer press.
          if (press.current === source || press.current === "space") cancel();
          else arm(null);
        }}
        onKeyDown={(e) => {
          if (e.key === "Escape") cancel();
          if (e.key === " " && !e.repeat) press.current = "space";
          if (e.repeat && (e.key === "Enter" || e.key === " "))
            e.preventDefault();
        }}
        onKeyUp={(e) => {
          if (e.key === " " && press.current !== "space") e.preventDefault();
        }}
        onClick={(e) => {
          // A held pointer must not confirm a later Enter press or submit
          // a different amount. Keyboard and assistive clicks have detail 0.
          if (e.detail > 0 && press.current !== source) return;
          press.current = null;
          if (!direct && to !== max) return action("raise");
          if (confirming) {
            arm(null);
            return action("allin");
          }
          e.currentTarget.focus({ preventScroll: true });
          arm(source);
        }}
      >
        <span>{confirming ? "确认全下" : label}</span>
        {direct ? (
          <small>{chips}</small>
        ) : (
          <small className="raise-cost" data-limit={"投入 " + chips}>
            {inputOK ? "投入 " + fmt(to - g.seats[0].bet) : "无效金额"}
          </small>
        )}
      </button>
    );
  }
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
          <RaiseAmount
            min={min}
            max={max}
            big={g.big}
            top={g.top}
            calledPot={g.pot + l.call}
            value={to}
            change={(value) => {
              cancel();
              change(value);
            }}
            busy={busy}
          />
          {wager("raise")}
        </>
      )}
      {l.allin && wager("allin")}
    </>
  );
}
