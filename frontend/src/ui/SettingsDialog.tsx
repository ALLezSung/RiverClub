import { useEffect, useRef, useState } from "react";
import { Play, Settings2, SlidersHorizontal } from "lucide-react";
import {
  type Effects,
  type GamePreferences,
  type PlayFn,
  type Setting,
  request,
} from "../types";
import { Dialog } from "./Dialog";
import { PreferencesTab, saveFrequency } from "./Preferences";
import { Settings } from "./Settings";

const initial: Setting = {
  small: 100,
  stack: 20000,
  interval: 20,
  bots: Array(5).fill("normal"),
  styles: Array(5).fill("random"),
};
const blank = { name: "", url: "", model: "", key: "" };
const tabs = ["效果", "音效", "存档"] as const;

type Feedback = {
  close: () => void;
  notify: (message: string) => void;
  fail: (error: unknown) => void;
};

export function SettingsDialog({
  prefs,
  savePending,
  change,
  close,
}: {
  prefs: Effects;
  savePending: boolean;
  change: (patch: Partial<Effects>, dragging?: boolean) => void;
  close: () => void;
}) {
  const [tab, switchTab] = useState<(typeof tabs)[number]>("效果");
  return (
    <Dialog
      kind="settings"
      icon={<SlidersHorizontal />}
      title="游戏设置"
      close={close}
    >
      <div role="tablist" className="tabs" aria-label="游戏设置">
        {tabs.map((name) => (
          <button
            key={name}
            role="tab"
            aria-selected={tab === name}
            onClick={() => switchTab(name)}
          >
            {name}
          </button>
        ))}
      </div>
      <div
        key={tab}
        className="settings-panel"
        role="tabpanel"
        aria-label={tab}
      >
        <PreferencesTab
          tab={tab}
          p={prefs}
          change={change}
          savePending={savePending}
        />
      </div>
    </Dialog>
  );
}

// Only opening a new tournament requests model metadata. Commit the selected
// preferences and start with the same version-checked command.
export function NewGameDialog({
  prefs,
  savePending,
  play,
  pending,
  busy,
  close,
  notify,
  fail,
}: Feedback & {
  prefs: Effects;
  savePending: boolean;
  play: PlayFn;
  pending: boolean;
  busy: boolean;
}) {
  const [server, load] = useState<GamePreferences>();
  const [config, edit] = useState(initial);
  const [failed, setFailed] = useState(false);
  const [attempt, retry] = useState(0);
  const [model, showModel] = useState<{ seat?: number }>();
  useEffect(() => {
    let cancelled = false;
    setFailed(false);
    request<GamePreferences>("settings")
      .then((data) => {
        if (cancelled) return;
        load(data);
        edit(data.settings ?? initial);
      })
      .catch(() => {
        if (!cancelled) setFailed(true);
      });
    return () => {
      cancelled = true;
    };
  }, [attempt]);

  if (model && server)
    return (
      <ModelDialog
        {...{ fail, notify }}
        close={() => showModel(undefined)}
        saved={(profile) => {
          load({ ...server, profiles: [...server.profiles, profile] });
          if (model.seat !== undefined)
            edit({
              ...config,
              bots: config.bots.map((mode, i) =>
                i === model.seat ? "ai:" + profile.id : mode,
              ),
            });
          showModel(undefined);
        }}
      />
    );
  return (
    <Dialog
      kind="new-game"
      icon={<Play fill="currentColor" />}
      title="新游戏"
      busy={pending}
      close={close}
    >
      <div className="settings-panel" inert={pending}>
        {server ? (
          <>
            <Settings
              {...{ config, edit }}
              addModel={(seat) => showModel({ seat })}
              profiles={server.profiles}
            />
            <div className="buttons">
              <small role="status">{saveFrequency(prefs, savePending)}</small>
              <button onClick={() => edit(initial)}>恢复默认</button>
              <button
                className="gold"
                disabled={busy || savePending}
                onClick={() =>
                  play("new", {
                    settings: config,
                    settings_version: server.settings_version,
                  })
                }
              >
                <Play fill="currentColor" />
                开始游戏
              </button>
            </div>
          </>
        ) : failed ? (
          <p role="alert">
            配置读取失败{" "}
            <button onClick={() => retry((n) => n + 1)}>重试</button>
          </p>
        ) : (
          <p role="status">正在读取配置…</p>
        )}
      </div>
    </Dialog>
  );
}

// The key lives only while this component is mounted. Saving a model must
// not reset or rebase a draft that was edited before opening this dialog.
function ModelDialog({
  close,
  fail,
  notify,
  saved,
}: Feedback & {
  saved: (profile: GamePreferences["profiles"][number]) => void;
}) {
  const [form, fill] = useState(blank);
  const [busy, wait] = useState(false);
  const active = useRef(true);
  useEffect(() => {
    active.current = true;
    return () => {
      active.current = false;
    };
  }, []);
  async function saveProfile(test: boolean) {
    if (busy) return;
    wait(true);
    try {
      const { id } = await request<{ id: string }>(
        "profiles?test=" + test,
        form,
      );
      if (!active.current) return;
      if (test) notify("模型连接成功");
      else {
        saved({
          id,
          name: form.name.trim(),
          url: form.url.trim(),
          model: form.model.trim(),
        });
        notify("模型配置已添加");
      }
    } catch (e) {
      if (active.current) fail(e);
    } finally {
      wait(false);
    }
  }
  return (
    <Dialog
      kind="model"
      icon={<Settings2 />}
      title="添加模型"
      busy={busy}
      close={close}
    >
      <p>兼容 OpenAI 协议</p>
      {(["name", "url", "model", "key"] as const).map((k, i) => (
        <label key={k}>
          {["配置名称", "Base URL", "Model ID", "API Key"][i]}
          <input
            type={k === "key" ? "password" : "text"}
            autoComplete="off"
            disabled={busy}
            placeholder={
              [
                "牌手一号",
                "https://example.com/v1",
                "模型名称",
                "本地模型可留空",
              ][i]
            }
            value={form[k]}
            onChange={(e) => fill({ ...form, [k]: e.target.value })}
          />
        </label>
      ))}
      <div className="buttons">
        <button disabled={busy} onClick={() => saveProfile(true)}>
          测试连接
        </button>
        <button
          disabled={busy}
          className="gold"
          onClick={() => saveProfile(false)}
        >
          保存模型
        </button>
      </div>
    </Dialog>
  );
}
