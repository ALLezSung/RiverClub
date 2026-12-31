import {
  type RefObject,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
} from "react";
import { Star, Pencil, Check, X, Play, Trash2 } from "lucide-react";
import { request, RequestError } from "../types";
import { ModalLayer } from "../ui/Dialog";
import { ImageCard } from "../table/Scene";
import { errorText, Saved, bb } from "./data";
type Page = { items: Saved[]; more: boolean; unavailable?: number };
export type HistoryPosition = { row: number; id?: string; top?: number };
export function History({
  watch,
  offset,
  page,
  position,
}: {
  watch: (item: Saved) => void;
  offset: number;
  page: (offset: number) => void;
  position: RefObject<HistoryPosition | undefined>;
}) {
  const [list, store] = useState<Page>();
  const [editing, edit] = useState("");
  const [text, change] = useState("");
  const [error, fail] = useState("");
  const [busy, wait] = useState(false);
  const [selected, select] = useState<Saved>();
  const [refresh, reload] = useState(0);
  const root = useRef<HTMLElement>(null);
  useEffect(() => {
    let live = true;
    request<Page>("history?offset=" + offset)
      .then((v) => {
        if (!live) return;
        if (offset && !v.items.length && !v.unavailable && !v.more) {
          position.current = { row: 23 };
          page(offset - 24);
          return;
        }
        store(v);
      })
      .catch((e) => {
        if (live) {
          store(undefined);
          fail(errorText(e));
        }
      })
      .finally(() => {
        if (live) wait(false);
      });
    return () => {
      live = false;
    };
  }, [offset, page, position, refresh]);
  useLayoutEffect(() => {
    const saved = position.current;
    const section = root.current;
    if (!list || !saved || !section || busy) return;
    const rows =
      section.querySelectorAll<HTMLButtonElement>(".saved-hand .gold");
    const index = list.items.findIndex((item) => item.id === saved.id);
    const target =
      rows[index < 0 ? Math.min(saved.row, rows.length - 1) : index];
    if (saved.top !== undefined && section.parentElement)
      section.parentElement.scrollTop = saved.top;
    (target ?? section).focus({ preventScroll: true });
    target?.scrollIntoView({ block: "nearest" });
    position.current = undefined;
  }, [list, busy, position]);
  async function update(item: Saved, action: "rename" | "delete") {
    if (!list || busy) return;
    wait(true);
    fail("");
    const title = text.trim();
    const path = "history/" + encodeURIComponent(item.id) + "/" + action;
    try {
      const result = await request<{ revision: string }>(path, {
        revision: item.revision,
        ...(action === "rename" ? { title } : {}),
      });
      if (action === "delete") {
        // Refill this page from the next one, preserving unreadable rows.
        if (root.current) position.current = { row: list.items.indexOf(item) };
        select(undefined);
        reload((n) => n + 1);
        return;
      }
      store({
        ...list,
        items: list.items.map((v) =>
          v.id === item.id ? { ...v, title, revision: result.revision } : v,
        ),
      });
      edit("");
    } catch (e) {
      if (!(e instanceof RequestError) || e.code === "favorite_conflict") {
        // A lost reply may already have committed. Never resend the edit.
        fail(
          e instanceof RequestError ? e.message : "操作未确认，请核对收藏列表",
        );
        select(undefined);
        edit("");
        reload((n) => n + 1);
        return;
      }
      fail(errorText(e));
    }
    wait(false);
  }
  function cancel() {
    select(undefined);
    fail("");
  }
  return (
    <section className="favorites" ref={root} tabIndex={-1}>
      {!selected && error && <p role="alert">{error}</p>}
      {!list && error && (
        <button
          onClick={() => {
            fail("");
            reload((n) => n + 1);
          }}
        >
          重新加载
        </button>
      )}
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
      {list?.items.map((v, row) => (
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
                void update(v, "rename");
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
                  {v.stamp === null
                    ? "时间未知"
                    : new Date(v.stamp).toLocaleDateString("zh-CN")}
                  　{v.size} 人桌 · 第 {v.number} 手 · {bb(v.net)}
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
              <button
                aria-label="删除收藏"
                title="删除收藏"
                className="delete-favorite"
                disabled={busy || !!editing}
                onClick={() => {
                  fail("");
                  select(v);
                }}
              >
                <Trash2 />
              </button>
              <button
                className="gold"
                disabled={busy}
                onClick={() => {
                  position.current = {
                    id: v.id,
                    row,
                    top: root.current?.parentElement?.scrollTop,
                  };
                  watch(v);
                }}
              >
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
      {selected && (
        <ModalLayer close={cancel} busy={busy}>
          <article
            className="save-editor"
            role="alertdialog"
            aria-modal="true"
            aria-labelledby="delete-favorite-title"
            aria-describedby="delete-favorite-detail"
          >
            <h2 id="delete-favorite-title">
              <Trash2 />
              删除收藏？
            </h2>
            <p id="delete-favorite-detail">
              <bdi>{selected.title}</bdi>
              <small>
                {selected.stamp === null
                  ? "时间未知"
                  : new Date(selected.stamp).toLocaleString("zh-CN")}{" "}
                · {selected.size} 人桌 · 第 {selected.number} 手
              </small>
              删除后将无法从历史对局复盘这手牌。比赛存档和个人统计不受影响。
            </p>
            {error && <p role="alert">{error}</p>}
            <div className="buttons">
              <button disabled={busy} onClick={cancel}>
                取消
              </button>
              <button
                disabled={busy}
                className="red"
                onClick={() => void update(selected, "delete")}
              >
                {busy ? "删除中…" : "确认删除"}
              </button>
            </div>
          </article>
        </ModalLayer>
      )}
    </section>
  );
}
