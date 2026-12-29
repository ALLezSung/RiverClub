export type PlayFn = (
  op: string,
  data?: Record<string, unknown>,
) => Promise<boolean>;
export type Setting = {
  small: number;
  stack: number;
  interval: number;
  bots: string[];
  styles: string[];
};
export type Seat = {
  name: string;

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
  show: boolean;
  runout: boolean;
  best: Record<string, string[]>;
  equity?: {
    shares: Record<string, number>;
    main: boolean;
    exact: boolean;
  } | null;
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
export type Cue =
  | {
      kind: "deal";
      dealer: number;
      order: number[];
      blinds: Game["events"];
      level_up: boolean;
    }
  | { kind: "act"; seat: number; move: string; amount: number; large: boolean }
  | {
      kind: "collect";
      bets: number[];
      refunds: number[];
      transfers: { seat: number; pool: number; amount: number }[];
    }
  | { kind: "street"; street: number }
  | {
      kind: "award";
      pool: number;
      awards: { seat: number; amount: number; label: string }[];
    }
  | { kind: "out"; seats: number[] }
  | { kind: "champion"; seat: number }
  | { kind: "turn" | "open" | "duel" | "skip" };
export type State = {
  cues?: Cue[];
  instance: string;
  revision: number;
  version: string;
  game: Game | null;
  saving: boolean;
  saved_hand: number | null;
  saved_current: boolean;
  save_error: string;
  starred: boolean;
  notice: string;
  fast: boolean;
  spectate: boolean;
};
export type Profile = { id: string; name: string; url: string; model: string };
export type Effects = {
  autosave: boolean;
  save_interval: number;
  ink: "classic" | "four";
  speed: number;
  decor: boolean;
  shake: boolean;
  crt: boolean;
  muted: boolean;
  master: number;
  music: number;
  game: number;
  ui: number;
};
export type EffectFrame = {
  effects: Effects;
  effects_revision: number;
  instance: string;
};
export type GamePreferences = {
  settings: Setting | null;
  profiles: Profile[];
  settings_version: string;
};
export type SaveSummary = {
  id: string;
  stamp: number | null;
  title: string;
  summary: string;
  custom: boolean;
  revision: number;
  rank: number | null;
};
export type Result = { hand: number; seats: Pick<Seat, "name" | "rank">[] };
export const fmt = (x: number) => x.toLocaleString("en-US");
export const streets = ["翻牌前", "翻牌圈", "转牌圈", "河牌圈"];
export const modes: Record<string, string> = {
  random: "随机",
  normal: "普通",
  hard: "困难",
  easy: "简单",
  ai: "AI",
  human: "玩家",
};
export const styles: Record<string, string> = {
  random: "随机",
  balanced: "均衡型",
  nit: "极紧型 Nit",
  tag: "紧凶型 TAG",
  lag: "松凶型 LAG",
  tight_passive: "紧弱型",
  loose_passive: "松弱型",
  station: "跟注站",
  maniac: "疯狂型",
};
export class RequestError extends Error {
  readonly code?: string;
  constructor(message: string, code?: string) {
    super(message);
    this.code = code;
  }
}

export async function request<T>(path: string, payload?: unknown): Promise<T> {
  // A dropped HTTP response must not disable the client indefinitely.
  // Allow for a pending model turn and SQLite retry. Never repost a command.
  const signal = AbortSignal.timeout(30_000);
  const r = await fetch(
    "/api/" + path,
    payload
      ? {
          signal,
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        }
      : { signal },
  ).catch((e: unknown) => {
    if (signal.aborted) throw new Error("等待响应超时，请核对当前状态");
    throw e;
  });
  if (!r.ok) {
    const error = await r.json().catch(() => ({}));
    throw new RequestError(error.detail || "请求失败，请重试", error.code);
  }
  return r.json();
}
