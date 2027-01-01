import { useState, useEffect, useRef } from "react";
import {
  ChevronLeft,
  UserRound,
  Trophy,
  ChartNoAxesCombined,
  Grid2X2,
  Star,
} from "lucide-react";
import { ModalLayer } from "../ui/Dialog";
import { request, RequestError } from "../types";
import { Book, errorText, Saved } from "./data";
import { Overview, Behavior } from "./Insights";
import { Heatmap } from "./Heatmap";
import { History, HistoryPosition } from "./History";
import { Replay } from "./Replay";
import "./career.css";

export function Career({
  close,
  item,
  watch,
}: {
  close: () => void;
  item?: Saved;
  watch: (item?: Saved) => void;
}) {
  const [book, set] = useState<Book>();
  const [tab, show] = useState(0);
  const [offset, page] = useState(0);
  const position = useRef<HistoryPosition | undefined>(undefined);
  const [error, fail] = useState("");
  const [damaged, recovery] = useState(false);
  const [confirm, ask] = useState(0);
  const [busy, wait] = useState(false);
  useEffect(() => {
    request<Book>("career")
      .then(set)
      .catch((e) => {
        recovery(e instanceof RequestError && e.code === "damaged_career");
        fail(errorText(e));
      });
  }, []);
  useEffect(() => {
    if (!item) return;
    const esc = (e: KeyboardEvent) => {
      if (e.key === "Escape") watch();
    };
    window.addEventListener("keydown", esc);
    return () => window.removeEventListener("keydown", esc);
  }, [item, watch]);
  async function clear() {
    if (confirm === 1) {
      ask(2);
      return;
    }
    if (busy) return;
    wait(true);
    try {
      set(
        await request<Book>("career/clear", {
          confirm: damaged ? "清空损坏统计" : "清空统计",
        }),
      );
      recovery(false);
      fail("");
    } catch (e) {
      fail(errorText(e));
    } finally {
      wait(false);
      ask(0);
    }
  }
  if (item)
    return <Replay key={item.id} item={item} close={() => watch(undefined)} />;
  return (
    <>
      <ModalLayer close={close} className="profile-page">
        <div
          className="vault"
          role="dialog"
          aria-modal="true"
          aria-label="玩家档案"
        >
          <div className="book-head">
            <button onClick={close}>
              <ChevronLeft />
              主菜单
            </button>
            <h2>
              <UserRound />
              玩家档案
            </h2>
            <span>RIVER CLUB</span>
          </div>
          <div className="tabs" role="tablist">
            {["生涯总览", "行为分析", "起手牌", "历史对局"].map((label, i) => {
              const Icon = [Trophy, ChartNoAxesCombined, Grid2X2, Star][i];
              return (
                <button
                  key={i}
                  role="tab"
                  aria-selected={tab === i}
                  onClick={() => show(i)}
                >
                  <Icon />
                  {label}
                </button>
              );
            })}
          </div>
          <div key={tab} className="book-content" role="tabpanel">
            {tab === 3 ? (
              <History key={offset} {...{ watch, offset, page, position }} />
            ) : (
              <>
                {error && <p role="alert">{error}</p>}
                {damaged && tab === 0 && (
                  <section className="repair-book">
                    <p>
                      历史对局仍可查看。请先关闭游戏并备份 data
                      文件夹。若无需恢复原有统计，可以清空统计后重新累计。
                    </p>
                    <button className="red" onClick={() => ask(1)}>
                      清空损坏的统计
                    </button>
                  </section>
                )}
                {book && tab === 0 && (
                  <Overview book={book} clear={() => ask(1)} />
                )}
                {book && tab === 1 && <Behavior book={book} />}
                {book && tab === 2 && <Heatmap rows={book.cards} />}
              </>
            )}
          </div>
        </div>
      </ModalLayer>
      {!!confirm && (
        <ModalLayer close={() => ask(0)} busy={busy}>
          <article role="alertdialog" aria-modal="true">
            <h2>{confirm === 1 ? "清空个人统计？" : "再次确认清空统计"}</h2>
            <p>
              {confirm === 1
                ? "将移除生涯数据、行为分析和起手牌统计。收藏、游戏存档、模型与设置都会保留。"
                : damaged
                  ? "当前数据无法导出。确认已备份或不再需要原统计后再清空，此操作无法撤销。"
                  : "清空后无法恢复。要先留一份记录，可以取消并导出 CSV。"}
            </p>
            <div className="buttons">
              <button disabled={busy} onClick={() => ask(0)}>
                取消
              </button>
              <button className="red" disabled={busy} onClick={clear}>
                {confirm === 1 ? "继续" : "确认清空"}
              </button>
            </div>
          </article>
        </ModalLayer>
      )}
    </>
  );
}
