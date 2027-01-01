import { useState, useEffect, useLayoutEffect, useRef } from "react";
import { createRoot } from "react-dom/client";
import {
  Play,
  FolderOpen,
  UserRound,
  SlidersHorizontal,
  Maximize,
  Minimize,
  Volume2,
  VolumeX,
  Spade,
  ChevronRight,
  Save,
  House,
  RefreshCw,
} from "lucide-react";
import { CardInk, ImageCard, Sky } from "./table/Scene";
import { SaveList } from "./ui/SaveList";
import { Updates } from "./ui/Updates";
import { IconButton } from "./ui/IconButton";
import { Dialog, dismissLobby } from "./ui/Dialog";
import { NewGameDialog, SettingsDialog } from "./ui/SettingsDialog";
import { Table } from "./table/Table";
import type { Saved } from "./career/data";
import { Career } from "./career/Career";
import { fmt } from "./types";
import { useSession } from "./useSession";
import "@fontsource/press-start-2p/latin-400.css";
import "@fontsource/silkscreen/latin-400.css";
import "./style.css";
import "./ui/prefs.css";
import { Preferences, usePreferences } from "./ui/Preferences";

import { mixer } from "./media/mixer";
import { Atmosphere } from "./media/Atmosphere";
import { useVisualBudget } from "./media/useVisualBudget";
import "./media/theatre.css";

declare const __RIVER_VERSION__: string;

function App() {
  const [panel, open] = useState<
    | ""
    | "new"
    | "settings"
    | "career"
    | "updates"
    | { review: Saved }
    | "load"
    | { exit: { version: string; hand: number } }
  >("");
  const review =
    typeof panel === "object" && "review" in panel ? panel.review : undefined;
  // A replay replaces the dialog. Keep the original trigger across remounts.
  const trigger = useRef<HTMLButtonElement | null>(null);
  const enter =
    (name: "new" | "career" | "settings" | "load" | "updates") =>
    (event: React.MouseEvent<HTMLButtonElement>) => {
      trigger.current = event.currentTarget;
      open(name);
    };
  useLayoutEffect(() => {
    if (!panel) {
      trigger.current?.focus({ preventScroll: true });
      trigger.current = null;
    }
  }, [panel]);
  const close = () => open("");
  const dismiss = () => dismissLobby(close, prefs.decor);
  const openSettings = () => open("settings");
  const { prefs, ready, savePending, receive, change } = usePreferences(fail);
  const sound = !prefs.muted;
  const audioButton = (
    <IconButton
      title={sound ? "关闭音效" : "开启音效"}
      aria-label="快速静音"
      aria-pressed={!sound}
      onClick={() => change({ muted: sound })}
    >
      {sound ? <Volume2 /> : <VolumeX />}
    </IconButton>
  );
  const [toast, flash] = useState(""),
    [full, fullscreen] = useState(false);
  const timer = useRef(0);
  function notify(t: string) {
    flash(t);
    clearTimeout(timer.current);
    timer.current = window.setTimeout(() => flash(""), 3200);
  }
  function fail(e: unknown) {
    notify(e instanceof Error ? e.message : "连接失败");
  }
  const { s, online, pending, busy, play } = useSession(
    () => {
      close();
      notify("");
    },
    receive,
    fail,
    notify,
  );
  useEffect(() => {
    const changed = () => fullscreen(!!document.fullscreenElement);
    document.addEventListener("fullscreenchange", changed);
    return () => {
      clearTimeout(timer.current);
      document.removeEventListener("fullscreenchange", changed);
    };
  }, []);
  const g = s?.game;
  const visual = useVisualBudget(prefs, !!g);

  useEffect(() => {
    // A gesture can arrive before the stored mute preference.
    if (ready) mixer.effect(prefs);
  }, [prefs, ready]);
  useEffect(() => {
    if (!g) mixer.visit({ scene: "neon", duel: false, suspense: false });
  }, [!!g]);
  useEffect(() => {
    const unlock = () => mixer.unlock(),
      visibility = () => {
        mixer.visibility();
        document.body.classList.toggle("obscured", document.hidden);
      };
    visibility();
    window.addEventListener("keydown", unlock, true);
    window.addEventListener("pointerdown", unlock, true);
    document.addEventListener("visibilitychange", visibility);
    window.addEventListener("focus", visibility);
    window.addEventListener("blur", visibility);
    return () => {
      window.removeEventListener("keydown", unlock, true);
      window.removeEventListener("pointerdown", unlock, true);
      document.removeEventListener("visibilitychange", visibility);
      window.removeEventListener("focus", visibility);
      window.removeEventListener("blur", visibility);
    };
  }, []);
  return (
    <div
      className={
        "app " +
        (g ? "game" : "home") +
        (prefs.crt ? " crt" : "") +
        (visual.decor ? " decor" : prefs.decor ? " limited" : "") +
        (prefs.shake ? " shake" : "")
      }
      onClickCapture={(e) => {
        const b = (e.target as HTMLElement).closest("button");
        if (b && !b.disabled)
          mixer.ui(b.matches(".gold,.red") ? "confirm" : "click");
      }}
      onPointerOverCapture={(e) => {
        const b = (e.target as HTMLElement).closest("button");
        if (
          b &&
          !b.disabled &&
          (!(e.relatedTarget instanceof Node) || !b.contains(e.relatedTarget))
        )
          mixer.ui("hover");
      }}
      onInputCapture={(e) => {
        if ((e.target as HTMLElement).matches("input[type=range]"))
          mixer.ui("slide");
      }}
    >
      <Preferences.Provider value={visual}>
        <CardInk.Provider value={prefs.ink}>
          <Sky />
          {!g && !review && visual.decor && <Atmosphere />}
          {!g ? (
            <div className="lobby-frame" hidden={!!review}>
              <header className="brand">
                <span>
                  <Spade fill="currentColor" size={22} /> RIVER CLUB
                </span>
                <div className="row">
                  {audioButton}
                  <IconButton
                    title="切换全屏"
                    onClick={() =>
                      full
                        ? document.exitFullscreen()
                        : document.documentElement
                            .requestFullscreen()
                            .catch(fail)
                    }
                  >
                    {full ? <Minimize /> : <Maximize />}
                  </IconButton>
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
                    disabled={busy}
                    onClick={enter("new")}
                  >
                    <Play fill="currentColor" />
                    新游戏
                    <ChevronRight />
                  </button>
                  <button
                    className="big"
                    disabled={busy || savePending}
                    onClick={enter("load")}
                  >
                    <FolderOpen />
                    加载存档
                    <ChevronRight />
                  </button>
                  <button className="big" onClick={enter("career")}>
                    <UserRound />
                    玩家档案
                    <ChevronRight />
                  </button>
                  <button className="big" onClick={enter("settings")}>
                    <SlidersHorizontal />
                    游戏设置
                    <ChevronRight />
                  </button>
                </nav>
              </main>
              <footer>
                <span>V {__RIVER_VERSION__}</span>
                <button onClick={enter("updates")} title="从 GitHub 检查更新">
                  <RefreshCw />
                  检查更新
                </button>
              </footer>
            </div>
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
                ].map(([k, v]) => (
                  <div key={k} className="metric">
                    <small>{k}</small>
                    <b>{v}</b>
                  </div>
                ))}
                <div className="row">
                  {audioButton}
                  <IconButton title="游戏设置" onClick={openSettings}>
                    <SlidersHorizontal />
                  </IconButton>
                  <IconButton
                    title={
                      s.saved_hand
                        ? `保存游戏 · 上次保存于第 ${s.saved_hand} 手`
                        : "保存游戏"
                    }
                    aria-label="保存游戏"
                    disabled={busy || s.saving || (s.fast && !g.over)}
                    onClick={() => play("save")}
                  >
                    <Save />
                  </IconButton>
                  <IconButton
                    title="回到主菜单"
                    disabled={s.saving || busy}
                    onClick={() =>
                      open({ exit: { version: s.version, hand: g.hand } })
                    }
                  >
                    <House />
                  </IconButton>
                </div>
              </header>
              <Table
                key={s.version.split("-")[0]}
                s={s}
                play={play}
                busy={busy}
                returnMenu={() =>
                  s.save_error || !s.saved_current
                    ? open({ exit: { version: s.version, hand: g.hand } })
                    : play("menu")
                }
              />
            </>
          )}
          {!g && panel === "updates" && <Updates close={dismiss} />}
          {!g && (panel === "career" || review) && (
            <Career
              close={dismiss}
              item={review}
              watch={(item) => open(item ? { review: item } : "career")}
            />
          )}
          {!g && panel === "new" && (
            <NewGameDialog
              close={dismiss}
              {...{ savePending, play, pending, busy, fail, notify }}
            />
          )}
          {panel === "settings" && (
            <SettingsDialog
              close={dismiss}
              {...{ prefs, savePending, change }}
            />
          )}
          {!g && panel === "load" && (
            <Dialog
              kind="load"
              title="加载存档"
              icon={<FolderOpen />}
              close={dismiss}
            >
              <SaveList busy={busy || savePending} play={play} />
            </Dialog>
          )}
          {typeof panel === "object" && "exit" in panel && (
            <Dialog
              kind="exit"
              title="回到主菜单"
              icon={<House />}
              close={close}
            >
              {s?.saved_hand && <p>上次保存于第 {s.saved_hand} 手。</p>}
              <p>离开后，未保存的进度将丢失。</p>
              <div className="buttons">
                <button onClick={close}>继续游戏</button>
                <button
                  className="gold"
                  disabled={busy}
                  onClick={() => {
                    close();
                    void play("menu", panel.exit);
                  }}
                >
                  确认离开
                </button>
              </div>
            </Dialog>
          )}
          {(!online || toast || s?.saving || s?.save_error) && (
            <div className="toast" role="status">
              {!online
                ? "连接中断，正在重连…"
                : s?.saving
                  ? "等待 AI 行动后保存…"
                  : s?.save_error || toast}
            </div>
          )}
        </CardInk.Provider>
      </Preferences.Provider>
    </div>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
