import { useContext, useState, useEffect } from "react";
import {
  ChevronLeft,
  Eye,
  EyeOff,
  Play,
  Pause,
  StepBack,
  StepForward,
  RotateCcw,
} from "lucide-react";
import { Game, Seat, fmt, modes, styles, request } from "../types";
import { mixer } from "../media/mixer";
import { Surface } from "../table/Surface";
import { Preferences } from "../ui/Preferences";
import { Saved, bb, pct, errorText, signed } from "./data";

type Suggestion = { move: string; target: number };
type Frame = {
  game: Game;
  index: number;
  steps: number;
  net: number;
  odds: number | null;
  advice: { equity: number | null; option: Suggestion | null } | null;
  caption: string;
};
function option(opt: Suggestion, g: Game) {
  if (opt.move === "raise")
    return (g.top ? "Raise" : "Bet") + " 至 " + fmt(opt.target);
  if (opt.move === "call") return "Call " + fmt(g.legal.call);
  return opt.move === "check"
    ? "Check"
    : opt.move === "allin"
      ? "All in"
      : "Fold";
}

function Notes({ frame: f, omni }: { frame: Frame; omni: boolean }) {
  const g = f.game;
  const equity = f.advice?.equity ?? g.equity?.shares["0"];
  const actor = g.actor === null ? null : g.seats[g.actor];
  const result = g.done;
  return (
    <aside className="review-notes">
      <small>
        第 {g.hand} 手　·　{fmt(g.small)} / {fmt(g.big)}
      </small>
      <h3>{f.caption}</h3>
      <dl>
        <div>
          <dt>底池</dt>
          <dd>{fmt(g.pot)}</dd>
        </div>
        <div>
          <dt>{actor ? actor.name + "的跟注赔率" : "跟注赔率"}</dt>
          <dd>{f.odds === null ? "—" : pct(f.odds)}</dd>
        </div>
        <div>
          <dt>你的{g.equity?.exact ? "" : "估算"}权益</dt>
          <dd>{equity == null ? "—" : pct(equity)}</dd>
        </div>
        <div>
          <dt>{result ? "实际净盈亏" : "当前筹码变化"}</dt>
          <dd className={f.net < 0 ? "negative" : "positive"}>
            {signed(f.net)}
            <small>{bb(f.net / g.big)}</small>
          </dd>
        </div>
      </dl>
      <div className="local-ref">
        <small>{result ? "底池分配" : "本地策略参考"}</small>
        {result ? (
          g.pots.length ? (
            g.pots.map((p, i) => (
              <b key={i}>
                {i ? "边池 " + i : "主池"} · {fmt(p.amount)} →{" "}
                {p.winners.map((k) => g.seats[k].name).join(" / ")}
              </b>
            ))
          ) : (
            <b>无人跟注，退回大盲</b>
          )
        ) : f.advice?.option ? (
          <>
            <b>{option(f.advice.option, g)}</b>
            <p>这是混合策略中的一种选择，其他行动也可能合理。</p>
          </>
        ) : (
          <p>
            {g.runout
              ? "所有下注已结束，逐街揭晓公共牌。"
              : "在你的行动点显示参考选择。"}
          </p>
        )}
      </div>
      {omni && (
        <div className="opponent-list">
          <small>全知视角 · 只影响显示</small>
          {g.seats.slice(1).map((v) => {
            const seat = v as Seat & { mode: string; style: string };
            return (
              <div key={v.name}>
                <strong>{v.name}</strong>
                <span>
                  {modes[seat.mode]} · {styles[seat.style]}
                </span>
              </div>
            );
          })}
        </div>
      )}
    </aside>
  );
}

type Target = { index: number; omni: boolean };
type Reply = { target: Target; frame?: Frame; error?: string };

export function Replay({ item, close }: { item: Saved; close: () => void }) {
  const { speed } = useContext(Preferences);
  // A retry or a quick A → B → A seek is a new request, even at the same step.
  const [target, seek] = useState<Target>({ index: 0, omni: false });
  const [reply, receive] = useState<Reply>();
  const [auto, play] = useState(false);
  const { index, omni } = target;
  const frame = reply?.frame;
  const pending = reply?.target !== target;
  const error = pending ? undefined : reply?.error;
  const stale = frame?.index !== index || !!error;
  useEffect(() => {
    mixer.visit({ scene: "velvet", duel: false, suspense: false });
    const pause = () => {
      if (document.hidden) play(false);
    };
    document.addEventListener("visibilitychange", pause);
    return () => {
      document.removeEventListener("visibilitychange", pause);
      mixer.visit({ scene: "neon", duel: false, suspense: false });
    };
  }, []);
  useEffect(() => {
    let live = true;
    request<Frame>(
      "review/" + item.id + "?step=" + target.index + "&omni=" + target.omni,
    )
      .then((data) => {
        if (!live) return;
        receive({ target, frame: data });
        if (data.index >= data.steps - 1) play(false);
      })
      .catch((e) => {
        if (live) {
          receive((old) => ({
            target,
            frame: old?.frame,
            error: errorText(e),
          }));
          play(false);
        }
      });
    return () => {
      live = false;
    };
  }, [item.id, target]);
  useEffect(() => {
    if (!auto || pending || stale) return;
    const id = window.setTimeout(() => {
      seek((current) =>
        current === target ? { ...target, index: target.index + 1 } : current,
      );
    }, 1450 / speed);
    return () => clearTimeout(id);
  }, [auto, target, pending, stale, speed]);
  const go = (n: number) => {
    play(false);
    seek({ index: n, omni });
  };
  const last = frame ? frame.steps - 1 : 0;
  // Mask before the normal response arrives. Keep the same canvas and
  // texture cache across a perspective switch.
  const visible =
    frame && !omni && "mode" in frame.game.seats[1]
      ? {
          ...frame,
          game: {
            ...frame.game,
            seats: frame.game.seats.map((seat, i) =>
              i && (!frame.game.show || seat.folded)
                ? { ...seat, hole: [] }
                : seat,
            ),
          },
        }
      : frame;
  return (
    <main className="reviewer">
      <div className="review-head">
        <button autoFocus onClick={close}>
          <ChevronLeft />
          历史对局
        </button>
        <strong>{item.title}</strong>
        <button
          className={omni ? "mint" : ""}
          aria-pressed={omni}
          onClick={() => seek({ index, omni: !omni })}
        >
          {omni ? <Eye /> : <EyeOff />}全知视角
        </button>
      </div>
      {error ? (
        <div className="review-message" role="alert">
          {error}
          <button onClick={() => seek({ ...target })}>重试</button>
        </div>
      ) : (
        stale && (
          <div className="review-message" role="status">
            正在读取第 {index + 1} 步…
          </div>
        )
      )}
      {visible && (
        <>
          <div className="review-stage" aria-hidden={stale} aria-busy={pending}>
            <Surface
              g={visible.game}
              best={Object.values(visible.game.best).flat()}
              omni={omni && "mode" in visible.game.seats[1]}
            />
          </div>
          {!stale && (
            <Notes
              frame={visible}
              omni={omni && "mode" in visible.game.seats[1]}
            />
          )}
        </>
      )}
      <div className="review-controls">
        <button disabled={!index || pending} onClick={() => go(index - 1)}>
          <StepBack />
          上一步
        </button>
        <button
          className="gold"
          disabled={!auto && (pending || stale)}
          onClick={() => {
            if (!auto && index === last) seek({ index: 0, omni });
            play(!auto);
          }}
        >
          {auto ? (
            <>
              <Pause />
              暂停
            </>
          ) : index === last ? (
            <>
              <RotateCcw />
              重播
            </>
          ) : (
            <>
              <Play />
              播放
            </>
          )}
        </button>
        <button
          disabled={index >= last || pending}
          onClick={() => go(index + 1)}
        >
          下一步
          <StepForward />
        </button>
        <input
          aria-label="复盘进度"
          disabled={!frame}
          type="range"
          value={index}
          min={0}
          max={last}
          onChange={(e) => go(+e.target.value)}
        />
        <b>
          {frame ? index + 1 : 0} / {frame?.steps || 0}
        </b>
      </div>
    </main>
  );
}
