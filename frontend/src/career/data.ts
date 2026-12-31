export type Sample = {
  n: number;
  vpip: number;
  pfr: number;
  wins: number;
  bb: number;
};
export type Rows = Record<string, Sample>;
export type Count = [number, number];
export type Book = {
  totals: {
    entries: number;
    finished: number;
    hands: number;
    wins: number;
    ranks: number;
    profit: Count | null;
    loss: Count | null;
    best: string;
    bb: number;
  };
  metrics: Record<string, Count>;
  sections: string[][];
  definitions: Record<string, string>;
  sizes: number[][];
  cards: Rows;
  by_position: Rows;
  by_depth: Rows;
  by_size: Rows;
  category: Rows;
  made: Rows;
  portrait: string;
};
export type Saved = {
  id: string;
  revision: string;
  title: string;
  number: number;
  holes: string[];
  board: string[];
  size: number;
  net: number;
  big: number;
  stamp: number | null;
};
export const pct = (a: number, b = 1) =>
  b ? ((100 * a) / b).toFixed(1) + "%" : "—";
export const bb = (n: number, digits = 2) =>
  (n > 0 ? "+" : "") + n.toFixed(digits) + " BB";
export const signed = (n: number) =>
  (n > 0 ? "+" : "") + n.toLocaleString("en-US");
export function errorText(e: unknown) {
  return e instanceof Error ? e.message : "读取档案失败";
}
