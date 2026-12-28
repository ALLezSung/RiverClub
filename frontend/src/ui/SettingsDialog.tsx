import { useEffect, useRef, useState } from "react";
import { Check, Settings2, SlidersHorizontal } from "lucide-react";
import {
  type Effects,
  type GamePreferences,
  type Setting,
  request,
} from "../types";
import { Dialog } from "./Dialog";
import { PreferencesTab } from "./Preferences";
import { Settings } from "./Settings";

const initial: Setting = {
  small: 100,
  stack: 20000,
  interval: 20,
  bots: Array(5).fill("normal"),
  styles: Array(5).fill("random"),
};
const blank = { name: "", url: "", model: "", key: "" };
const tabs = ["游戏", "效果", "音效"];

type Feedback = {
  close: () => void;
  notify: (message: string) => void;
  fail: (error: unknown) => void;
};
type Props = Feedback & {
  inGame: boolean;
  prefs: Effects;
  change: (patch: Partial<Effects>) => void;
};

// This dialog owns one editable snapshot. Loading effects in the middle
// of a hand never loads the saved list of model names or server URLs.
export function SettingsDialog({
  inGame,
  prefs,
  change,
  close,
  notify,
  fail,
}: Props) {
  const [tab, switchTab] = useState(inGame ? 1 : 0);
  const [server, load] = useState<GamePreferences>();
  const [config, edit] = useState(initial);
  const [failed, setFailed] = useState(false);
  const [model, showModel] = useState(false);
  const [busy, wait] = useState(false);
  const active = useRef(true);
  useEffect(() => {
    active.current = true;
    return () => {
      active.current = false;
    };
  }, []);

  // Once requested, finish loading the editable snapshot even if the
  // player switches tabs. Keep in-game sound/effects independent of it.
  const [wantGame, requestGame] = useState(!inGame);
  useEffect(() => {
    if (!wantGame || server) return;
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
  }, [wantGame, server]);

  async function saveSettings() {
    if (!server || busy) return;
    wait(true);
    try {
      await request<Setting>(
        "settings?expected=" + server.settings_version,
        config,
      );
      if (active.current) {
        close();
        notify("初始设置已保存");
      }
    } catch (e) {
      if (active.current) fail(e);
    } finally {
      wait(false);
    }
  }

  if (model && server)
    return (
      <ModelDialog
        {...{ fail, notify }}
        close={() => showModel(false)}
        saved={(profile) => {
          load({ ...server, profiles: [...server.profiles, profile] });
          showModel(false);
        }}
      />
    );
  return (
    <Dialog
      kind="settings"
      icon={<SlidersHorizontal />}
      title="游戏设置"
      busy={busy}
      close={close}
    >
      <div role="tablist" className="tabs" aria-label="游戏设置">
        {tabs.map((name, i) => (
          <button
            key={name}
            role="tab"
            aria-selected={tab === i}
            disabled={busy}
            onClick={() => {
              if (!i) requestGame(true);
              switchTab(i);
            }}
          >
            {name}
          </button>
        ))}
      </div>
      <div
        key={tab}
        className="settings-panel"
        role="tabpanel"
        aria-label={tabs[tab]}
        inert={busy}
      >
        {tab ? (
          <PreferencesTab sound={tab === 2} p={prefs} change={change} />
        ) : server ? (
          <>
            <Settings
              {...{ config, edit }}
              addModel={() => showModel(true)}
              profiles={server.profiles}
            />
            <div className="buttons">
              {inGame && <small>比赛设置将在下一场新游戏中生效。</small>}
              <button onClick={() => edit(initial)}>恢复默认</button>
              <button onClick={saveSettings} className="gold">
                <Check />
                保存设置
              </button>
            </div>
          </>
        ) : (
          <p role="status">
            {failed ? "设置读取失败，请重新打开" : "正在读取设置…"}
          </p>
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
      <p>OpenAI 兼容协议 · 仅发送当前席位可见的信息</p>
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
      <small>仅填写受信任的地址。测试连接会发送一次模型请求。</small>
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
