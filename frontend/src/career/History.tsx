import { useEffect, useState } from "react";
import { Star, Pencil, Check, X, Play } from "lucide-react";
import { request } from "../types";
import { ImageCard } from "../table/Scene";
import { errorText, Saved, bb } from "./data";
type Page = { items: Saved[]; more: boolean; unavailable?: number };
export function History({
  watch,
  offset,
  page,
}: {
  watch: (item: Saved) => void;
  offset: number;
  page: (offset: number) => void;
}) {
  const [list, store] = useState<Page>();
  const [editing, edit] = useState("");
  const [text, change] = useState("");
  const [error, fail] = useState("");
  const [busy, wait] = useState(false);
  useEffect(() => {
    let live = true;
    request<Page>("history?offset=" + offset)
      .then((v) => {
        if (live) store(v);
      })
      .catch((e) => {
        if (live) fail(errorText(e));
      });
    return () => {
      live = false;
    };
  }, [offset]);
  async function rename() {
    if (!list || busy) return;
    wait(true);
    try {
      await request("history/" + editing + "/rename", { title: text.trim() });
      store({
        ...list,
        items: list.items.map((v) =>
          v.id === editing ? { ...v, title: text.trim() } : v,
        ),
      });
      edit("");
      fail("");
    } catch (e) {
      fail(errorText(e));
    } finally {
      wait(false);
    }
  }
  return (
    <section className="favorites">
      {error && <p role="alert">{error}</p>}
      {!!list?.unavailable && (
        <p role="alert">
          本页有 {list.unavailable} 手收藏无法读取，原记录已保留。
        </p>
      )}
      {list && !list.unavailable && !list.items.length && (
        <div className="no-stars">
          <Star />
          <h3>还没有收藏的手牌</h3>
          <p>在一手牌结算时点击星标，就能在这里重放。</p>
        </div>
      )}
      {list?.items.map((v) => (
        <div key={v.id} className="saved-hand">
          <div className="thumb">
            {v.holes.map((c) => (
              <ImageCard key={c} code={c} />
            ))}
            <span />
            {v.board.map((c) => (
              <ImageCard key={c} code={c} />
            ))}
          </div>
          {editing === v.id ? (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                rename();
              }}
            >
              <input
                autoFocus
                maxLength={60}
                disabled={busy}
                aria-label="收藏名称"
                value={text}
                onChange={(e) => change(e.target.value)}
              />
              <button
                className="mint"
                disabled={busy || !text.trim()}
                aria-label="保存名称"
              >
                <Check />
              </button>
              <button
                type="button"
                aria-label="取消改名"
                disabled={busy}
                onClick={() => edit("")}
              >
                <X />
              </button>
            </form>
          ) : (
            <>
              <div className="saved-title">
                <strong title={v.title}>{v.title}</strong>
                <small>
                  {new Date(v.stamp).toLocaleDateString("zh-CN")}　{v.size} 人桌
                  · 第 {v.number} 手 · {bb(v.net)}
                </small>
              </div>
              <button
                aria-label="重命名"
                disabled={busy}
                onClick={() => {
                  edit(v.id);
                  change(v.title);
                }}
              >
                <Pencil />
              </button>
              <button className="gold" disabled={busy} onClick={() => watch(v)}>
                <Play />
                复盘
              </button>
            </>
          )}
        </div>
      ))}
      {!!list && (offset > 0 || list.more) && (
        <div className="pager">
          <button disabled={busy || !offset} onClick={() => page(offset - 24)}>
            上一页
          </button>
          第 {offset / 24 + 1} 页
          <button
            disabled={busy || !list.more}
            onClick={() => page(offset + 24)}
          >
            下一页
          </button>
        </div>
      )}
    </section>
  );
}
