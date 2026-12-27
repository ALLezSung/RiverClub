import { createContext, useRef, useState } from "react";
import { request, Effects, EffectFrame } from "../types";

export const defaults: Effects = {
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
type Change = (d: Partial<Effects>) => void;

// Every committed server image is ordered within its process. Overlay only
// local fields still waiting for acknowledgement, never a stale full form.
export function usePreferences(fail: (e: unknown) => void) {
  const [prefs, set] = useState(defaults);
  const server = useRef<EffectFrame | null>(null);
  const inFlight = useRef<Partial<Effects> | null>(null);
  const queued = useRef<Partial<Effects>>({});
  function render() {
    set({
      ...defaults,
      ...server.current?.effects,
      ...inFlight.current,
      ...queued.current,
    });
  }
  function receive(frame: EffectFrame, live = false) {
    const old = server.current;
    if (
      old &&
      (frame.instance !== old.instance
        ? !live
        : frame.effects_revision < old.effects_revision)
    )
      return;
    server.current = frame;
    render();
  }
  async function flush() {
    if (inFlight.current) return;
    while (Object.keys(queued.current).length) {
      const patch = queued.current;
      inFlight.current = patch;
      queued.current = {};
      try {
        const frame = await request<EffectFrame>(
          "effects?snapshot=true",
          patch,
        );
        receive(frame);
      } catch (e) {
        fail(e);
      } finally {
        inFlight.current = null;
        render();
      }
    }
  }
  const change: Change = (patch) => {
    queued.current = { ...queued.current, ...patch };
    render();
    void flush();
  };
  return { prefs, change, receive };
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
export function PreferencesTab({
  sound,
  p,
  change,
}: {
  sound: boolean;
  p: Effects;
  change: Change;
}) {
  return (
    <section className="options">
      {sound ? (
        <>
          {(
            [
              ["master", "主音量"],
              ["music", "背景音乐"],
              ["game", "游戏音效"],
              ["ui", "UI 音效"],
            ] as const
          ).map(([k, text]) => (
            <label className="option" key={k}>
              {text}
              <input
                aria-label={text}
                type="range"
                min={0}
                max={100}
                step={1}
                value={p[k]}
                onChange={(e) => change({ [k]: +e.target.value })}
              />
              <b>{p[k]}%</b>
            </label>
          ))}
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
      <small>
        更改即时生效并自动保存{sound ? "" : "，动画速度不改变电脑思考时限"}。
      </small>
    </section>
  );
}
