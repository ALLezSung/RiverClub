import { useEffect, useState } from "react";
import { FolderOpen, ChevronRight } from "lucide-react";
import { type SaveSummary, type PlayFn, request } from "../types";

// Each dialog has its own snapshot. Never expose a previous list while
// fetching a newly saved game, even if the dialog is reopened immediately.
export function SaveList({ busy, play }: { busy: boolean; play: PlayFn }) {
  const [rows, setRows] = useState<SaveSummary[]>();
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let active = true;
    request<SaveSummary[]>("saves")
      .then((data) => {
        if (active) setRows(data);
      })
      .catch(() => {
        if (active) setFailed(true);
      });
    return () => {
      active = false;
    };
  }, []);
  return (
    <div className="saves" aria-busy={!rows && !failed}>
      {(!rows || rows.length === 0) && (
        <center>
          <FolderOpen size={48} />
          <p role="status">
            {failed
              ? "存档读取失败，请重新打开"
              : rows
                ? "暂无存档"
                : "正在读取存档…"}
          </p>
        </center>
      )}
      {rows?.map((v) => (
        <button
          key={v.id}
          disabled={busy}
          onClick={() => play("load", { id: v.id })}
        >
          <div>
            {v.title}
            <small>{new Date(v.stamp).toLocaleString("zh-CN")}</small>
          </div>
          <ChevronRight />
        </button>
      ))}
    </div>
  );
}
