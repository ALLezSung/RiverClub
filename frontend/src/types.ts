export type Setting = {
  small: number;
  stack: number;
  interval: number;
  bots: string[];
};
export type Seat = {
  name: string;
  mode: string;
  chips: number;
  bet: number;
  paid: number;
  folded: boolean;
  action: string;
  rank: number;
  won: number;
  hole: string[];
  label: string;
  playing: boolean;
};
export type Game = {
  hand: number;
  street: number;
  small: number;
  big: number;
  level: number;
  interval: number;
  top: number;
  pot: number;
  nbet: number;
  stack: number;
  actor: number | null;
  sb: number;
  bb: number;
  dealer: number;
  done: boolean;
  over: boolean;
  board: string[];
  seats: Seat[];
  events: [number, number, string, number][];
  pots: { amount: number; winners: number[] }[];
  legal: {
    call: number;
    fold: boolean;
    check: boolean;
    minimum: number | null;
    maximum: number;
    allin: boolean;
  };
};
export type State = {
  instance: string;
  revision: number;
  version: string;
  game: Game | null;
  saving: boolean;
  notice: string;
  fast: boolean;
  spectate: boolean;
};
export type Profile = { id: string; name: string; url: string; model: string };
export type MenuData = {
  settings: Setting | null;
  profiles: Profile[];
  saves: { id: string; stamp: number; title: string }[];
  state: State;
};
export const fmt = (x: number) => x.toLocaleString("en-US");
export const streets = ["翻牌前", "翻牌圈", "转牌圈", "河牌圈"];
export const modes: Record<string, string> = {
  normal: "普通",
  hard: "困难",
  easy: "简单",
  ai: "AI",
  human: "玩家",
};
export async function request<T>(path: string, payload?: unknown): Promise<T> {
  const r = await fetch(
    "/api/" + path,
    payload
      ? {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        }
      : {},
  );
  if (!r.ok)
    throw new Error(
      (await r.json().catch(() => ({}))).detail || "请求失败，请重试",
    );
  return r.json();
}
