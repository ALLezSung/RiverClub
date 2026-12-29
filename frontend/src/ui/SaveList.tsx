import {
  memo,
  useCallback,
  useEffect,
  useId,
  useLayoutEffect,
  useRef,
  useState,
} from "react";
import {
  ChevronRight,
  FolderOpen,
  PencilLine,
  Play,
  Trash2,
  X,
} from "lucide-react";
import {
  type SaveSummary,
  type Result,
  type PlayFn,
  request,
  RequestError,
} from "../types";
import { IconButton } from "./IconButton";
import { ModalLayer } from "./Dialog";
import { PixelCup, Standings } from "./Standings";
import "./saves.css";

type Edit = { action: "rename" | "delete"; save: SaveSummary };
type Selection = Edit | { action: "result"; save: SaveSummary };
type Props = { busy: boolean; play: PlayFn };

const dateTime = new Intl.DateTimeFormat("zh-CN", {
  dateStyle: "short",
  timeStyle: "medium",
});

function savedAt(stamp: SaveSummary["stamp"]) {
  // An invalid legacy timestamp must not hide other, recoverable games.
  if (stamp === null) return "时间未知";
  const date = new Date(stamp);
  return Number.isFinite(date.getTime()) ? dateTime.format(date) : "时间未知";
}

function SavedResult({
  save,
  close,
  refresh,
}: {
  save: SaveSummary;
  close: () => void;
  refresh: (message: string) => void;
}) {
  const [result, setResult] = useState<Result>();
  const rank = result?.seats[0].rank ?? save.rank;
  const [error, fail] = useState("");
  const heading = useId();
  useEffect(() => {
    let active = true;
    request<Result>(
      `saves/${encodeURIComponent(save.id)}/result?revision=${save.revision}`,
    )
      .then((data) => {
        if (active) setResult(data);
      })
      .catch((e: unknown) => {
        if (!active) return;
        if (e instanceof RequestError && e.code === "save_conflict")
          refresh(e.message);
        else
          fail(
            e instanceof RequestError ? e.message : "结果读取失败，请重新打开",
          );
      });
    return () => {
      active = false;
    };
  }, [save, refresh]);
  return (
    <ModalLayer close={close}>
      <article
        role="dialog"
        className="end saved-result"
        aria-modal="true"
        aria-labelledby={heading}
      >
        <h2 id={heading}>
          {rank && <PixelCup rank={rank} />}
          比赛结果
          <IconButton title="关闭结果" onClick={close}>
            <X />
          </IconButton>
        </h2>
        {save.custom && <bdi>{save.title}</bdi>}
        {result ? (
          <Standings {...result} />
        ) : error ? (
          <p role="alert">{error}</p>
        ) : (
          <p role="status">正在读取结果…</p>
        )}
        <button className="wide" onClick={close}>
          返回存档列表
        </button>
      </article>
    </ModalLayer>
  );
}

// Keep the selected revision until confirmation, even if another window
// updates the slot. Never replay a destructive request on a newer revision.
function SaveEditor({
  edit: { action, save },
  cancel,
  changed,
  refresh,
}: {
  edit: Edit;
  cancel: () => void;
  changed: (row?: SaveSummary) => void;
  refresh: (message: string) => void;
}) {
  const rename = action === "rename";
  const input = useRef<HTMLInputElement>(null);
  const [draft, setDraft] = useState(save.title);
  const [pending, wait] = useState(false);
  const [error, fail] = useState("");
  const heading = useId();
  const description = useId();
  const title = draft.trim();
  // Count Unicode code points just like the API, including emoji as one.
  const length = Array.from(title).length;
  const invalid =
    rename &&
    (length > 40 ||
      !/[^\s\p{Cf}]/u.test(title) ||
      /[\x00-\x1f\x7f-\x9f\u2028\u2029]/.test(title));

  useLayoutEffect(() => {
    input.current?.focus();
    input.current?.select();
  }, []);

  async function submit() {
    if (pending || invalid) return;
    wait(true);
    fail("");
    const path = "saves/" + encodeURIComponent(save.id) + "/" + action;
    const revision = save.revision;
    try {
      if (rename) {
        changed(await request<SaveSummary>(path, { revision, title }));
      } else {
        await request(path, { revision });
        changed();
      }
    } catch (e) {
      if (!(e instanceof RequestError)) {
        refresh("操作未确认，请核对存档");
      } else if (e.code === "save_conflict") {
        refresh(e.message);
      } else {
        fail(e.message);
        wait(false);
      }
    }
  }

  return (
    <ModalLayer close={cancel} busy={pending}>
      <article
        className="save-editor"
        role={rename ? "dialog" : "alertdialog"}
        aria-modal="true"
        aria-labelledby={heading}
        aria-describedby={description}
      >
        <h2 id={heading}>
          {rename ? <PencilLine /> : <Trash2 />}
          {rename ? "重命名存档" : "删除存档？"}
        </h2>
        <form
          aria-busy={pending}
          onSubmit={(e) => {
            e.preventDefault();
            void submit();
          }}
        >
          {rename ? (
            <label>
              存档名称
              <input
                ref={input}
                readOnly={pending}
                value={draft}
                aria-label="存档名称"
                aria-invalid={invalid}
                aria-describedby={description}
                onChange={(e) => {
                  setDraft(e.target.value);
                  fail("");
                }}
              />
              <small id={description}>
                {invalid
                  ? "请输入 1–40 个字符，不含换行或控制字符"
                  : length + " / 40"}
              </small>
            </label>
          ) : (
            <p id={description}>
              <bdi>{save.title}</bdi>
              <small>
                {savedAt(save.stamp)}
                {save.custom && " · " + save.summary}
              </small>
              删除后无法恢复。玩家统计和收藏不受影响。
            </p>
          )}
          {error && <p role="alert">{error}</p>}
          <div className="buttons">
            <button type="button" disabled={pending} onClick={cancel}>
              取消
            </button>
            <button
              className={rename ? "gold" : "red"}
              disabled={pending || invalid}
            >
              {pending ? "处理中…" : rename ? "确认重命名" : "确认删除"}
            </button>
          </div>
        </form>
      </article>
    </ModalLayer>
  );
}

const SaveRow = memo(function SaveRow({
  save,
  busy,
  play,
  edit,
  reload,
}: Props & {
  save: SaveSummary;
  edit: (selection: Selection) => void;
  reload: () => void;
}) {
  const meta = useId();
  const { id, revision, title, stamp, custom, summary, rank } = save;
  return (
    <li>
      <button
        className={rank ? "save-load complete" : "save-load"}
        aria-label={rank ? "查看结果" : "载入"}
        aria-describedby={meta}
        disabled={busy}
        onClick={async () => {
          if (rank) {
            edit({ action: "result", save });
            return;
          }
          if (!(await play("load", { id, revision }))) reload();
        }}
      >
        {rank && <PixelCup rank={rank} />}
        <span id={meta}>
          {rank && <strong>已完赛 · 第 {rank} 名</strong>}
          <b dir="auto">{title}</b>
          <small>
            <time>{savedAt(stamp)}</time>
            {custom && <span>{summary}</span>}
          </small>
        </span>
        {rank ? (
          <span>
            查看结果 <ChevronRight />
          </span>
        ) : (
          <span>
            <Play fill="currentColor" />
            载入
          </span>
        )}
      </button>
      <IconButton
        title="重命名"
        aria-describedby={meta}
        disabled={busy}
        onClick={() => edit({ action: "rename", save })}
      >
        <PencilLine />
      </IconButton>
      <IconButton
        title="删除"
        aria-describedby={meta}
        disabled={busy}
        onClick={() => edit({ action: "delete", save })}
      >
        <Trash2 />
      </IconButton>
    </li>
  );
});

// Each dialog gets a fresh list. A stale or failed load also invalidates
// every clickable row until we know which snapshots are still available.
export function SaveList(props: Props) {
  const [rows, setRows] = useState<SaveSummary[]>();
  const [edit, setEdit] = useState<Selection>();
  const [message, notify] = useState("");
  const [attempt, retry] = useState(0);
  const list = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let active = true;
    request<SaveSummary[]>("saves")
      .then((data) => {
        if (active) setRows(data);
      })
      .catch(() => {
        if (active) notify("存档读取失败，请重新打开");
      });
    return () => {
      active = false;
    };
  }, [attempt]);

  const refresh = useCallback((message = "") => {
    notify(message);
    setEdit(undefined);
    setRows(undefined);
    retry((n) => n + 1);
    list.current?.focus();
  }, []);

  return (
    <>
      <div className="saves" ref={list} tabIndex={-1}>
        {message && <p role="alert">{message}</p>}
        {rows?.length ? (
          <ul>
            {rows.map((save) => (
              <SaveRow
                key={save.id}
                {...props}
                save={save}
                edit={setEdit}
                reload={refresh}
              />
            ))}
          </ul>
        ) : (
          (rows || !message) && (
            <p role="status">
              <FolderOpen size={48} />
              {rows ? "暂无存档" : "正在读取存档…"}
            </p>
          )
        )}
      </div>
      {edit?.action === "result" ? (
        <SavedResult
          save={edit.save}
          close={() => setEdit(undefined)}
          refresh={refresh}
        />
      ) : (
        edit && (
          <SaveEditor
            edit={edit}
            cancel={() => setEdit(undefined)}
            refresh={refresh}
            changed={(row) => {
              notify("");
              setEdit(undefined);
              setRows(
                row
                  ? rows?.map((s) => (s.id === row.id ? row : s))
                  : rows?.filter((s) => s.id !== edit.save.id),
              );
              if (!row) list.current?.focus();
            }}
          />
        )
      )}
    </>
  );
}
