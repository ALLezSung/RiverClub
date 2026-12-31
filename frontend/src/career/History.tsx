import {
  type RefObject,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
} from "react";
import { Star, Pencil, Check, X, Play, Trash2 } from "lucide-react";
import { request, RequestError } from "../types";
import { ImageCard } from "../table/Scene";
import { errorText, Saved, bb } from "./data";
type Page = { items: Saved[]; more: boolean; unavailable?: number };
type Edit = { item: Saved; action: "rename" | "delete" };
export type HistoryPosition = {
  row: number;
  id?: string;
  top?: number;
  control?: Edit["action"];
};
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
  const [editing, edit] = useState<Edit>();
  const [text, change] = useState("");
  const [error, fail] = useState("");
  const [busy, wait] = useState(false);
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
    const selector = saved.control
      ? "[data-action=" + saved.control + "]"
      : ".gold";
    const rows = section.querySelectorAll<HTMLButtonElement>(
      ".saved-hand " + selector,
    );
    const index = list.items.findIndex((item) => item.id === saved.id);
    const target =
      rows[index < 0 ? Math.min(saved.row, rows.length - 1) : index];
    if (saved.top !== undefined && section.parentElement)
      section.parentElement.scrollTop = saved.top;
    (target ?? section).focus({ preventScroll: true });
    target?.scrollIntoView({ block: "nearest" });
    position.current = undefined;
  }, [list, busy, position, editing]);
  async function update() {
    if (!list || busy || !editing) return;
    const { item, action } = editing;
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
        edit(undefined);
        reload((n) => n + 1);
        return;
      }
      store({
        ...list,
        items: list.items.map((v) =>
          v.id === item.id ? { ...v, title, revision: result.revision } : v,
        ),
      });
      edit(undefined);
    } catch (e) {
      if (!(e instanceof RequestError) || e.code === "favorite_conflict") {
        // A lost reply may already have committed. Never resend the edit.
        fail(
          e instanceof RequestError ? e.message : "操作未确认，请核对收藏列表",
        );
        edit(undefined);
        reload((n) => n + 1);
        return;
      }
      fail(errorText(e));
    }
    wait(false);
  }
  function cancel() {
    if (!editing || busy || !list) return;
    position.current = {
      row: list.items.indexOf(editing.item),
      control: editing.action,
    };
    edit(undefined);
    fail("");
  }
  return (
    <section
      className="favorites"
      ref={root}
      tabIndex={-1}
      onKeyDown={(e) => {
        if (!editing || e.key !== "Escape" || e.nativeEvent.isComposing) return;
        e.preventDefault();
        e.stopPropagation();
        cancel();
      }}
    >
      {editing?.action !== "delete" && error && <p role="alert">{error}</p>}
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
          {editing?.item === v && editing.action === "rename" ? (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                void update();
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
                onClick={cancel}
              >
                <X />
              </button>
            </form>
          ) : (
            <>
              <div className="saved-title">
                <strong title={v.title}>{v.title}</strong>
                {editing?.item === v && error ? (
                  <small role="alert">{error}</small>
                ) : (
                  <small>
                    {v.stamp === null
                      ? "时间未知"
                      : new Date(v.stamp).toLocaleDateString("zh-CN")}
                    　{v.size} 人桌 · 第 {v.number} 手 · {bb(v.net)}
                  </small>
                )}
              </div>
              {editing?.item === v ? (
                <div
                  className="confirm-delete"
                  role="group"
                  aria-label="删除收藏"
                  onMouseDown={(e) => {
                    // A second click on the former trash icon lands on the
                    // prompt. Keep keyboard focus on the safe action.
                    if (!(e.target as Element).closest("button"))
                      e.preventDefault();
                  }}
                >
                  <span role="status">{busy ? "删除中…" : "删除收藏？"}</span>
                  <button
                    className="red"
                    aria-label="确认删除"
                    title="确认删除"
                    disabled={busy}
                    onClick={() => void update()}
                  >
                    <Check />
                  </button>
                  <button
                    autoFocus
                    aria-label="取消删除"
                    title="取消删除"
                    disabled={busy}
                    onClick={cancel}
                  >
                    <X />
                  </button>
                </div>
              ) : (
                <>
                  <button
                    aria-label="重命名"
                    data-action="rename"
                    disabled={busy}
                    onClick={() => {
                      fail("");
                      edit({ item: v, action: "rename" });
                      change(v.title);
                    }}
                  >
                    <Pencil />
                  </button>
                  <button
                    aria-label="删除收藏"
                    title="删除收藏"
                    className="delete-favorite"
                    data-action="delete"
                    disabled={busy || editing?.action === "rename"}
                    onClick={() => {
                      fail("");
                      edit({ item: v, action: "delete" });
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
