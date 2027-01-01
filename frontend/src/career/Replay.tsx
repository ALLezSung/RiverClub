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
import { Slider } from "../ui/Slider";
import { Saved, bb, pct, errorText, signed } from "./data";

type Suggestion = { move: string; target: number };
type KnownSeat = Seat & { mode: string; style: string };
type Frame = {
  game: Game;
  index: number;
  steps: number;
  hero_steps?: number[];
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
    <>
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
            const seat = v as KnownSeat;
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
    </>
  );
}

type Target = { index: number; omni: boolean; dragging?: boolean };
type Review = {
  target: Target;
  visited: Record<number, Frame | undefined>;
  frame?: Frame;
  first?: Frame;
  auto: boolean;
  error?: string;
};

// Drop the previous perspective immediately, including folded opponents'
// cards at showdown. A public hand already on the table stays face up.
function publicFrame(frame: Frame): Frame {
  const game = frame.game;
  const seats = game.seats.map((v, i) => {
    const { mode, style, ...seat } = v as KnownSeat;
    if (i && (!game.show || seat.folded)) seat.hole = [];
    return seat;
  });
  return { ...frame, game: { ...game, seats } };
}

// Only exact responses already seen in this hand and perspective qualify
// for instant seeking. Never prefetch a later action or deal.
function seek(old: Review, target: Target, auto = false): Review {
  const { index, omni } = target;
  const visited = old.target.omni === omni ? old.visited : {};
  let frame = visited[index];
  if (!frame && old.frame && old.frame.index <= index) {
    frame = old.target.omni && !omni ? publicFrame(old.frame) : old.frame;
  }
  return {
    target,
    visited,
    frame,
    first: old.first,
    auto: auto && !visited[index]?.game.done,
  };
}

export function Replay({ item, close }: { item: Saved; close: () => void }) {
  const { speed } = useContext(Preferences);
  const [review, update] = useState<Review>({
    target: { index: 0, omni: false },
    visited: {},
    auto: false,
  });
  const [slow, markSlow] = useState<Target>();
  const { target, frame, auto, error, first, visited } = review;
  const steps = first?.steps ?? 0;
  const turns = first?.hero_steps ?? [];
  const { index, omni } = target;
  const pending = !visited[index] && !error;
  const last = Math.max(steps - 1, 0);
  const revealed = !!frame && omni && "mode" in frame.game.seats[1];
  const pause = () => update((s) => (s.auto ? { ...s, auto: false } : s));
  useEffect(() => {
    mixer.visit({ scene: "velvet", duel: false, suspense: false });
    const hide = () => {
      if (document.hidden) pause();
    };
    document.addEventListener("visibilitychange", hide);
    return () => {
      document.removeEventListener("visibilitychange", hide);
      mixer.visit({ scene: "neon", duel: false, suspense: false });
      // Eviction is best effort. Closing a window can interrupt this request.
      void request(
        "review/" + encodeURIComponent(item.id) + "/close",
        {},
      ).catch(() => {});
    };
  }, [item.id]);
  useEffect(() => {
    if (!pending) return;
    let live = true;
    async function load() {
      try {
        const data = await request<Frame>(
          "review/" +
            encodeURIComponent(item.id) +
            "?step=" +
            index +
            "&omni=" +
            omni,
        );
        if (!live) return;
        if (
          data.index !== index ||
          data.game.hand !== item.number ||
          !Number.isInteger(data.steps) ||
          data.steps <= index ||
          (steps && data.steps !== steps) ||
          data.game.done !== (index === data.steps - 1) ||
          data.game.seats.some((seat) => "mode" in seat !== omni)
        )
          throw new Error("复盘位置不匹配，请重试");
        // A → B → A is a new request even when the index matches again.
        update((s) =>
          s.target !== target
            ? s
            : {
                ...s,
                frame: data,
                first: s.first ?? (omni ? publicFrame(data) : data),
                visited: { ...s.visited, [index]: data },
                auto: s.auto && index < data.steps - 1,
              },
        );
      } catch (e) {
        if (live)
          update((s) =>
            s.target !== target
              ? s
              : {
                  ...s,
                  auto: false,
                  frame: undefined,
                  error: errorText(e),
                },
          );
      }
    }
    // Coalesce pointer samples without delaying step buttons or keyboard input.
    const timer = target.dragging ? window.setTimeout(load, 40) : undefined;
    const status = window.setTimeout(() => markSlow(target), 180);
    if (!target.dragging) void load();
    return () => {
      live = false;
      clearTimeout(timer);
      clearTimeout(status);
    };
  }, [item.id, item.number, target, pending, steps]);
  useEffect(() => {
    if (!auto || pending) return;
    const id = window.setTimeout(() => {
      update((s) =>
        s.auto && s.target === target
          ? seek(s, { index: index + 1, omni }, true)
          : s,
      );
    }, 1450 / speed);
    return () => clearTimeout(id);
  }, [auto, target, pending, speed]);
  const go = (index: number, dragging = false) =>
    update((s) => seek(s, { index, omni, dragging }));
  return (
    <main className="reviewer">
      <div className="review-head">
        <button autoFocus onClick={close}>
          <ChevronLeft />
          历史对局
        </button>
        <strong>
          {pending && slow === target && steps ? (
            <span role="status">正在读取第 {index + 1} 步…</span>
          ) : frame?.game.done ? (
            item.title
          ) : (
            `${item.size} 人桌 · 第 ${item.number} 手`
          )}
        </strong>
        <button
          className={omni ? "mint" : ""}
          aria-pressed={omni}
          onClick={() => update((s) => seek(s, { index, omni: !omni }, s.auto))}
        >
          {omni ? <Eye /> : <EyeOff />}全知视角
        </button>
      </div>
      {error ? (
        <div className="review-message" role="alert">
          {error}
          <button onClick={() => go(index)}>重试</button>
        </div>
      ) : (
        !steps && (
          <div className="review-message" role="status">
            正在读取第 {index + 1} 步…
          </div>
        )
      )}
      {first && (
        <>
          <div className="review-stage" aria-busy={pending}>
            <Surface
              g={frame?.game ?? first.game}
              layoutOnly={!frame}
              best={frame ? Object.values(frame.game.best).flat() : []}
              omni={revealed}
            />
          </div>
          <aside className="review-notes" aria-busy={pending}>
            <small>
              第 {first.game.hand} 手　·　{fmt(first.game.small)} /{" "}
              {fmt(first.game.big)}
            </small>
            {frame ? <Notes frame={frame} omni={revealed} /> : <h3>…</h3>}
          </aside>
        </>
      )}
      <div
        className="review-controls"
        onKeyDown={(e) => {
          if (
            !turns.length ||
            !e.shiftKey ||
            e.altKey ||
            e.ctrlKey ||
            e.metaKey
          )
            return;
          if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
          e.preventDefault();
          const next =
            e.key === "ArrowRight"
              ? turns.find((step) => step > index)
              : turns.filter((step) => step < index).at(-1);
          if (next !== undefined) go(next);
        }}
      >
        <button disabled={!index} onClick={() => go(index - 1)}>
          <StepBack />
          上一步
        </button>
        <button
          className="gold"
          disabled={!auto && (!frame || !last)}
          onClick={() => {
            update((s) =>
              !s.auto && s.frame?.index === last
                ? seek(s, { index: 0, omni }, true)
                : { ...s, auto: !s.auto },
            );
          }}
        >
          {auto ? (
            <>
              <Pause />
              暂停
            </>
          ) : frame?.index === last ? (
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
        <button disabled={index >= last} onClick={() => go(index + 1)}>
          下一步
          <StepForward />
        </button>
        <Slider
          aria-label="复盘进度"
          railLabel={turns.length ? "你的行动点" : undefined}
          aria-keyshortcuts={
            turns.length ? "Shift+ArrowLeft Shift+ArrowRight" : undefined
          }
          title={
            turns.length
              ? "点击菱形或按 Shift + ← / → 跳到你的行动点"
              : undefined
          }
          aria-valuetext={
            frame && frame.index !== index
              ? `前往第 ${index + 1} 步，当前第 ${frame.index + 1} 步`
              : `第 ${index + 1} 步，共 ${steps} 步` +
                (turns.includes(index) ? "，你的行动" : "")
          }
          disabled={!last}
          value={index}
          min={0}
          max={last}
          onPointerDown={pause}
          onChange={(e) =>
            go(+e.target.value, e.currentTarget.matches(":active"))
          }
        >
          {turns.map((step, i) => {
            // Keep nearby targets separate even in a long sequence of raises.
            const gap = Math.min(
              step - (turns[i - 1] ?? -last),
              (turns[i + 1] ?? last * 2) - step,
            );
            return (
              <button
                key={step}
                type="button"
                className="turn-mark"
                aria-label={`第 ${step + 1} 步 · 你的行动`}
                aria-current={step === index ? "step" : undefined}
                style={{
                  left: (step / last) * 100 + "%",
                  maxWidth: (gap / last) * 100 + "%",
                }}
                onPointerDown={pause}
                onClick={() => go(step)}
              >
                <i />
              </button>
            );
          })}
        </Slider>
        <div className="review-readout">
          <b>
            {frame ? frame.index + 1 : "–"} / {steps}
          </b>
          {!!turns.length && (
            <small>
              <i />
              你的行动
            </small>
          )}
        </div>
      </div>
    </main>
  );
}
