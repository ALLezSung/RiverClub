import { useEffect, useRef, useState } from "react";
import type { EffectFrame, PlayFn, State } from "./types";
import { request } from "./types";

function sameTable(a: State, b: State) {
  return (
    a.instance === b.instance &&
    a.version.split("-")[0] === b.version.split("-")[0]
  );
}

// Only a live frame can switch server instances. The initial snapshot is
// complete, so neither a menu request nor its timing gates the first action.
export function useSession(
  onReplace: () => void,
  receive: (frame: EffectFrame, live?: boolean) => void,
  fail: (e: unknown) => void,
  notify: (message: string) => void,
) {
  const [s, set] = useState<State>();
  const [online, connect] = useState(true);
  const [pending, wait] = useState(false);
  const latest = useRef<State | undefined>(undefined);
  const lock = useRef<symbol | null>(null);
  function release() {
    lock.current = null;
    wait(false);
  }
  function accept(next: State, live = false) {
    const old = latest.current;
    if (old && old.instance === next.instance && old.version === next.version) {
      // A manual checkpoint does not advance the game. An earlier HTTP
      // reply can only lack this information, never clear a committed save.
      if (next.saved_current && !old.saved_current) {
        latest.current = {
          ...old,
          saved_hand: next.saved_hand,
          saved_current: true,
        };
        set(latest.current);
      }
      return;
    }
    if (
      old &&
      (old.instance !== next.instance ? !live : old.revision >= next.revision)
    )
      return;
    if (old ? !sameTable(old, next) : next.game) {
      // The new table is already authoritative over the old HTTP request.
      release();
      onReplace();
    }
    latest.current = next;
    set(next);
  }

  useEffect(() => {
    let socket: WebSocket,
      retry = 0,
      closed = false;
    function listen() {
      socket = new WebSocket(
        (location.protocol === "https:" ? "wss://" : "ws://") +
          location.host +
          "/api/live",
      );
      socket.onmessage = ({ data }) => {
        if (closed) return;
        const frame: State | EffectFrame = JSON.parse(data);
        if ("effects" in frame) receive(frame, true);
        else {
          accept(frame, true);
          connect(true);
        }
      };
      socket.onclose = () => {
        if (closed) return;
        connect(false);
        retry = window.setTimeout(listen, 1100);
      };
    }
    listen();
    return () => {
      closed = true;
      clearTimeout(retry);
      socket.close();
    };
  }, []);

  const play: PlayFn = async (op, data = {}) => {
    if (!s || !online || lock.current) return false;
    const token = Symbol(op);
    lock.current = token;
    wait(true);
    notify("");
    try {
      const next = await request<State>("play", {
        ...data,
        ...(op === "menu" ? { hand: data.hand ?? s.game?.hand } : {}),
        op,
        // An exit confirmation belongs to the moment it was opened.
        version: op === "menu" ? (data.version ?? s.version) : s.version,
      });
      if (lock.current !== token) return false;
      accept(next);
      // A reply from a replaced game must not close a newer dialog or
      // announce that the *current* game was saved.
      if (!latest.current || !sameTable(next, latest.current)) return false;
      if (op === "star") notify("已收藏到玩家档案 · 历史对局");
      if (
        op === "save" &&
        next.version === latest.current.version &&
        !latest.current.save_error
      )
        notify("已保存当前牌局");
      return true;
    } catch (e) {
      if (
        lock.current === token &&
        latest.current &&
        sameTable(s, latest.current) &&
        (op !== "save" || s.version === latest.current.version)
      )
        fail(e);
      return false;
    } finally {
      if (lock.current === token) release();
    }
  };
  return { s, online, pending, busy: pending || !online || !s, play };
}
