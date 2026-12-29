import { createContext, useEffect, useRef, useState } from "react";
import { request, Effects, EffectFrame } from "../types";
import { Slider } from "./Slider";

export const defaults: Effects = {
  autosave: true,
  save_interval: 1,
  ink: "classic",
  speed: 1,
  decor: true,
  shake: true,
  crt: false,
  muted: false,
  master: 70,
  music: 48,
  game: 76,
  ui: 55,
};
export const Preferences = createContext(defaults);
type Change = (d: Partial<Effects>, dragging?: boolean) => void;
const fields = Object.keys(defaults) as (keyof Effects)[];

// Every committed server image is ordered within its process. Overlay only
// local fields still waiting for acknowledgement, never a stale full form.
export function usePreferences(fail: (e: unknown) => void) {
  const [prefs, set] = useState(defaults);
  const [savePending, markPending] = useState(true);
  const server = useRef<EffectFrame | null>(null);
  const inFlight = useRef<Partial<Effects> | null>(null);
  const queued = useRef<Partial<Effects>>({});
  const timer = useRef(0);
  function render() {
    const next = {
      ...defaults,
      ...server.current?.effects,
      ...inFlight.current,
      ...queued.current,
    };
    // WebSocket and POST can acknowledge the same optimistic state.
    set((prev) =>
      fields.every((key) => prev[key] === next[key]) ? prev : next,
    );
    // Audio and display edits can be previewed locally. The service owns
    // the actual save schedule, including a change queued behind a slider.
    markPending(
      !server.current ||
        [inFlight.current, queued.current].some(
          (p) => p && ("autosave" in p || "save_interval" in p),
        ),
    );
  }
  function receive(frame: EffectFrame, live = false) {
    const old = server.current;
    if (old && frame.instance !== old.instance) {
      // Only a live connection can replace the server. A pending gesture
      // from another process must never overwrite the new profile.
      if (!live) return;
      clearTimeout(timer.current);
      timer.current = 0;
      queued.current = {};
      inFlight.current = null;
    } else if (old && frame.effects_revision < old.effects_revision) return;
    server.current = frame;
    render();
  }
  async function flush() {
    clearTimeout(timer.current);
    timer.current = 0;
    if (inFlight.current) return;
    while (!timer.current && Object.keys(queued.current).length) {
      const patch = queued.current;
      inFlight.current = patch;
      queued.current = {};
      const instance = server.current?.instance;
      const frame = await request<EffectFrame>(
        "effects?snapshot=true" +
          (instance ? "&instance=" + encodeURIComponent(instance) : ""),
        patch,
      ).catch((error: unknown) => {
        if (inFlight.current === patch) fail(error);
      });
      // This request may finish while its replacement already owns the queue.
      if (inFlight.current !== patch) return;
      if (frame) receive(frame);
      inFlight.current = null;
      render();
    }
  }
  useEffect(() => {
    const save = () => {
      if (document.hidden) void flush();
    };
    document.addEventListener("visibilitychange", save);
    return () => {
      clearTimeout(timer.current);
      document.removeEventListener("visibilitychange", save);
    };
  }, []);
  const change: Change = (patch, dragging = false) => {
    if (Object.keys(patch).length) {
      queued.current = { ...queued.current, ...patch };
      render();
    }
    if (dragging) {
      // Preview each sample locally. A pause or the final release commits it.
      clearTimeout(timer.current);
      timer.current = window.setTimeout(flush, 100);
    } else void flush();
  };
  return { prefs, savePending, change, receive };
}

function Toggle({
  caption,
  on,
  set,
}: {
  caption: string;
  on: boolean;
  set: (on: boolean) => void;
}) {
  return (
    <label className="option">
      {caption}
      <button
        type="button"
        aria-label={caption}
        role="switch"
        aria-checked={on}
        onClick={() => set(!on)}
      >
        {on ? "开" : "关"}
      </button>
    </label>
  );
}
export function saveFrequency(p: Effects, pending: boolean) {
  if (pending) return "正在同步存档设置…";
  if (!p.autosave) return "自动保存已关闭";
  return p.save_interval === 1
    ? "每手自动保存"
    : `每 ${p.save_interval} 手自动保存`;
}

export function PreferencesTab({
  tab,
  p,
  change,
  savePending,
}: {
  tab: "效果" | "音效" | "存档";
  p: Effects;
  change: Change;
  savePending: boolean;
}) {
  function range(
    k: "master" | "music" | "game" | "ui" | "save_interval",
    text: string,
  ) {
    const interval = k === "save_interval";
    return (
      <label className="option volume" key={k}>
        {text}
        <Slider
          aria-label={text}
          min={interval ? 1 : 0}
          max={100}
          step={1}
          disabled={interval && !p.autosave}
          value={p[k]}
          aria-valuetext={p[k] + (interval ? " 手" : "%")}
          onChange={(e) =>
            change({ [k]: +e.target.value }, e.currentTarget.matches(":active"))
          }
          onPointerUp={() => change({})}
          onPointerCancel={() => change({})}
          onBlur={() => change({})}
        />
        <b>
          {p[k]}
          {interval ? " 手" : "%"}
        </b>
      </label>
    );
  }
  if (tab === "存档")
    return (
      <section className="options save-options">
        <Toggle
          caption="自动保存"
          on={p.autosave}
          set={(autosave) => change({ autosave })}
        />
        {range("save_interval", "保存间隔")}
        <div>
          <h3 role="status">{saveFrequency(p, savePending)}</h3>
          {p.autosave ? (
            <p>按手数在结算后保存。你出局或比赛结束时，也会保存一次。</p>
          ) : (
            <p>对局中请手动保存。比赛结束时，仍会更新本场已有的存档。</p>
          )}
          <p>
            自动和手动保存共用一份存档，保留自定义名称。完赛后可在「加载存档」查看最终排名。
          </p>
        </div>
      </section>
    );
  return (
    <section className="options">
      {tab === "音效" ? (
        <>
          {range("master", "主音量")}
          {range("music", "背景音乐")}
          {range("game", "游戏音效")}
          {range("ui", "UI 音效")}
          <Toggle
            caption="全部静音"
            on={p.muted}
            set={(muted) => change({ muted })}
          />
        </>
      ) : (
        <>
          <label className="option">
            扑克牌配色
            <select
              aria-label="扑克牌配色"
              value={p.ink}
              onChange={(e) =>
                change({ ink: e.target.value as Effects["ink"] })
              }
            >
              <option value="classic">经典红黑</option>
              <option value="four">四色牌</option>
            </select>
          </label>
          <label className="option">
            动画速度
            <select
              aria-label="动画速度"
              value={p.speed}
              onChange={(e) => change({ speed: +e.target.value })}
            >
              {[0.5, 1, 1.5, 2].map((n) => (
                <option key={n} value={n}>
                  {n}×
                </option>
              ))}
            </select>
          </label>
          <Toggle
            caption="装饰性特效"
            on={p.decor}
            set={(decor) => change({ decor })}
          />
          <Toggle
            caption="屏幕震动"
            on={p.shake}
            set={(shake) => change({ shake })}
          />
          <Toggle
            caption="CRT 滤镜"
            on={p.crt}
            set={(crt) => change({ crt })}
          />
        </>
      )}
    </section>
  );
}
