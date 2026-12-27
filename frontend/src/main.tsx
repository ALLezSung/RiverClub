import { useState, useEffect, useRef } from "react";
import { createRoot } from "react-dom/client";
import {
  Play,
  FolderOpen,
  SlidersHorizontal,
  Maximize,
  Minimize,
  Volume2,
  VolumeX,
  Spade,
  X,
  ChevronRight,
  Save,
  House,
  Settings2,
} from "lucide-react";
import { ImageCard, Sky } from "./table/Scene";
import { Settings } from "./ui/Settings";
import { Table } from "./table/Table";
import { MenuData, Setting, State, request, fmt, streets } from "./types";
import "@fontsource/press-start-2p/latin-400.css";
import "@fontsource/silkscreen/latin-400.css";
import "./style.css";

let audio: AudioContext | undefined;
function click() {
  try {
    audio ??= new AudioContext();
    const o = audio.createOscillator(),
      gain = audio.createGain();
    o.type = "triangle";
    o.frequency.value = 640;
    o.frequency.exponentialRampToValueAtTime(240, audio.currentTime + 0.06);
    gain.gain.value = 0.085;
    gain.gain.exponentialRampToValueAtTime(0.001, audio.currentTime + 0.07);
    o.connect(gain);
    gain.connect(audio.destination);
    o.start();
    o.stop(audio.currentTime + 0.08);
  } catch {}
}
const initial: Setting = {
  small: 100,
  stack: 20000,
  interval: 20,
  bots: Array(5).fill("normal"),
};
export type PlayFn = (
  op: string,
  data?: Record<string, unknown>,
) => Promise<boolean>;
const blank = { name: "", url: "", model: "", key: "" };
function App() {
  const [s, set] = useState<State>(),
    [menu, store] = useState<MenuData>(),
    [panel, open] = useState("");
  const [config, edit] = useState(initial),
    [form, fill] = useState(blank),
    [sound, toggle] = useState(true);
  const [toast, flash] = useState(""),
    [full, fullscreen] = useState(false),
    [busy, wait] = useState(false),
    [online, connect] = useState(true);
  const timer = useRef(0),
    lock = useRef(false);
  function notify(t: string) {
    flash(t);
    clearTimeout(timer.current);
    timer.current = window.setTimeout(() => flash(""), 3200);
  }
  function fail(e: unknown) {
    notify(e instanceof Error ? e.message : "连接失败");
  }
  function accept(next: State, live = false) {
    set((old) => {
      if (!old) return next;
      if (old.instance !== next.instance) return live ? next : old;
      return old.revision > next.revision ? old : next;
    });
  }
  const refresh = async (init = false) => {
    const data = await request<MenuData>("menu");
    store(data);
    if (init) {
      edit(data.settings || initial);
      set((old) => old || data.state);
    }
  };
  useEffect(() => {
    refresh(true).catch(fail);
    let socket: WebSocket,
      again = 0,
      closed = false;
    function listen() {
      socket = new WebSocket(
        (location.protocol === "https:" ? "wss://" : "ws://") +
          location.host +
          "/api/live",
      );
      socket.onmessage = (e) => {
        const data = JSON.parse(e.data);
        accept(data, true);
        connect(true);
      };
      socket.onclose = () => {
        connect(false);
        if (!closed) again = window.setTimeout(listen, 1100);
      };
    }
    listen();
    document.onfullscreenchange = () =>
      fullscreen(!!document.fullscreenElement);
    return () => {
      closed = true;
      clearTimeout(again);
      socket.close();
    };
  }, []);
  const play: PlayFn = async (op, data = {}) => {
    if (!s || lock.current) return false;
    lock.current = true;
    wait(true);
    flash("");
    try {
      const next = await request<State>("play", {
        op,
        version: s.version,
        ...data,
      });
      accept(next);
      if (op === "save") notify("已保存当前牌局");
      if (op === "menu" || op === "save" || op === "new") await refresh();
      open("");
      return true;
    } catch (e) {
      fail(e);
      return false;
    } finally {
      wait(false);
      lock.current = false;
    }
  };
  async function saveSettings() {
    try {
      const settings = await request<Setting>("settings", config);
      edit(settings);
      await refresh();
      open("");
      notify("初始设置已保存");
    } catch (e) {
      fail(e);
    }
  }
  async function saveProfile(test: boolean) {
    wait(true);
    try {
      await request("profiles?test=" + test, form);
      if (test) {
        notify("模型连接成功");
        return;
      }
      await refresh();
      fill(blank);
      open("settings");
      notify("模型配置已添加");
    } catch (e) {
      fail(e);
    } finally {
      wait(false);
    }
  }
  const g = s?.game;
  const close = () => {
    if (panel === "model") {
      fill(blank);
      open("settings");
    } else open("");
  };
  useEffect(() => {
    document.onkeydown = (e) => {
      if (e.key === "Escape" && !busy) close();
    };
  }, [panel, busy]);
  return (
    <div
      className={"app " + (g ? "game" : "home")}
      onClickCapture={(e) => {
        if (sound && (e.target as HTMLElement).closest("button")) click();
      }}
    >
      <Sky />
      {!g ? (
        <>
          <header className="brand">
            <span>
              <Spade fill="currentColor" size={22} /> RIVER CLUB
            </span>
            <div className="row">
              <button
                className="icon"
                title={sound ? "关闭音效" : "开启音效"}
                onClick={() => toggle(!sound)}
              >
                {sound ? <Volume2 /> : <VolumeX />}
              </button>
              <button
                className="icon"
                title="切换全屏"
                onClick={() =>
                  full
                    ? document.exitFullscreen()
                    : document.documentElement.requestFullscreen().catch(fail)
                }
              >
                {full ? <Minimize /> : <Maximize />}
              </button>
            </div>
          </header>
          <main className="lobby">
            <div className="mark">
              <div className="fan">
                <ImageCard code="Ac" />
                <ImageCard code="Ah" />
                <ImageCard code="As" />
              </div>
              <div className="logo">
                <strong data-text="RIVER">RIVER</strong>
                <strong data-text="CLUB">CLUB</strong>
              </div>
              <span className="glint g1">✦</span>
              <span className="glint g2">✦</span>
              <span className="glint g3">✦</span>
            </div>
            <div className="subtitle">
              <i /> 霓 虹 德 州 <i />
            </div>
            <nav>
              <button
                className="gold big"
                disabled={busy || !menu || !s}
                onClick={() =>
                  play("new", { settings: menu?.settings || initial })
                }
              >
                <Play fill="currentColor" />
                新游戏
                <ChevronRight />
              </button>
              <button
                className="big"
                onClick={() => {
                  refresh().catch(fail);
                  open("load");
                }}
              >
                <FolderOpen />
                加载存档
                <ChevronRight />
              </button>
              <button
                className="big"
                onClick={() => {
                  edit(menu?.settings || initial);
                  open("settings");
                }}
              >
                <SlidersHorizontal />
                初始游戏设置
                <ChevronRight />
              </button>
            </nav>
          </main>
          <footer>
            <span>
              <i /> 本地单机
            </span>
            <span>V 0.1.0</span>
          </footer>
        </>
      ) : (
        <>
          <header className="hud">
            <div className="mini">
              <Spade fill="currentColor" /> RC
            </div>
            {[
              ["手数", "#" + g.hand],
              ["盲注", fmt(g.small) + " / " + fmt(g.big)],
              ["初始筹码", fmt(g.stack)],
              ["底池", fmt(g.pot)],
              ["阶段", g.done ? "结算" : streets[g.street]],
            ].map(([k, v]) => (
              <div key={k} className="metric">
                <small>{k}</small>
                <b>{v}</b>
              </div>
            ))}
            <div className="row">
              <button
                disabled={busy || s.saving || s.fast}
                onClick={() => play("save")}
              >
                <Save />
                保存游戏
              </button>
              <button disabled={s.saving || busy} onClick={() => open("exit")}>
                <House />
                回到主菜单
              </button>
            </div>
          </header>
          <Table
            key={s.version.split("-")[0]}
            s={s}
            play={play}
            busy={busy}
            returnMenu={() => play("menu")}
          />
        </>
      )}
      {panel && (
        <div
          className="shade"
          onMouseDown={(e) => {
            if (e.target === e.currentTarget && !busy) close();
          }}
        >
          <article role="dialog" aria-modal="true" className={panel}>
            <h2>
              {panel === "settings" ? (
                <SlidersHorizontal />
              ) : panel === "load" ? (
                <FolderOpen />
              ) : panel === "model" ? (
                <Settings2 />
              ) : (
                <House />
              )}
              {
                {
                  settings: "初始游戏设置",
                  load: "加载存档",
                  model: "添加模型",
                  exit: "回到主菜单",
                }[panel]
              }
              <button
                className="icon"
                disabled={busy}
                aria-label="关闭"
                onClick={close}
              >
                <X />
              </button>
            </h2>
            {panel === "settings" && (
              <Settings
                {...{ config, edit, initial, open, saveSettings }}
                profiles={menu?.profiles || []}
              />
            )}
            {panel === "load" && (
              <div className="saves">
                {!menu?.saves.length && (
                  <center>
                    <FolderOpen size={48} />
                    <p>暂无存档</p>
                  </center>
                )}
                {menu?.saves.map((v) => (
                  <button
                    key={v.id}
                    disabled={busy}
                    onClick={() => play("load", { id: v.id })}
                  >
                    <div>
                      {v.title}
                      <small>{new Date(v.stamp).toLocaleString("zh-CN")}</small>
                    </div>
                    <ChevronRight />
                  </button>
                ))}
              </div>
            )}
            {panel === "model" && (
              <>
                <p>OpenAI 兼容协议 · 仅发送当前席位可见的信息</p>
                {(["name", "url", "model", "key"] as const).map((k, i) => (
                  <label key={k}>
                    {["配置名称", "Base URL", "Model ID", "API Key"][i]}
                    <input
                      type={k === "key" ? "password" : "text"}
                      autoComplete="off"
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
              </>
            )}
            {panel === "exit" && (
              <>
                <p>离开后，未保存的进度将丢失。</p>
                <div className="buttons">
                  <button onClick={close}>继续游戏</button>
                  <button
                    className="gold"
                    disabled={busy}
                    onClick={() => play("menu")}
                  >
                    确认离开
                  </button>
                </div>
              </>
            )}
          </article>
        </div>
      )}
      {(!online || toast || s?.saving) && (
        <div className="toast">
          {!online
            ? "连接中断，正在重连…"
            : s?.saving
              ? "等待 AI 行动后保存…"
              : toast}
        </div>
      )}
    </div>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
