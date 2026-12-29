import { useEffect, useId, useRef, useState } from "react";
import { IconButton } from "../ui/IconButton";
import { ModalLayer } from "../ui/Dialog";
import { Eye, X } from "lucide-react";
import { request, fmt, styles, modes, State } from "../types";

type Numbers = {
  chips: number;
  depth: number;
  win_rate: number | null;
  average: number | null;
};
type Identity = { mode: string; style: string };

export function SeatInfo({
  index,
  s,
  close,
}: {
  index: number;
  s: State;
  close: () => void;
}) {
  const label = useId();
  const dismiss = useRef<HTMLButtonElement>(null);
  const path = "seats/" + index + "?epoch=" + s.version.split("-")[0];
  const [data, set] = useState<Numbers>();
  const [identity, reveal] = useState<Identity | "loading" | "failed">();
  const pending = identity === "loading";
  const [error, fail] = useState(false);
  useEffect(() => {
    let cancelled = false;
    fail(false);
    request<Numbers>(path + "&revision=" + s.revision)
      .then((v) => {
        if (!cancelled) set(v);
      })
      .catch(() => {
        if (!cancelled) fail(true);
      });
    return () => {
      cancelled = true;
    };
  }, [path, s.revision]);
  async function showHidden(button: HTMLButtonElement) {
    if (pending) return;
    reveal("loading");
    try {
      const profile = await request<Identity>(path + "&hidden=true");
      // The user may have closed this dialog or opened another seat.
      if (!button.isConnected) return;
      if (button === document.activeElement)
        dismiss.current?.focus({ preventScroll: true });
      reveal(profile);
    } catch {
      if (button.isConnected) reveal("failed");
    }
  }
  return (
    <ModalLayer close={close}>
      <article
        className="seat-info"
        role="dialog"
        aria-modal="true"
        aria-labelledby={label}
      >
        <h2 id={label}>
          {s.game!.seats[index].name} · 本场表现
          <IconButton ref={dismiss} title="关闭详情" onClick={close}>
            <X />
          </IconButton>
        </h2>
        <dl className="stats-list" aria-busy={!data && !error}>
          <dt>当前筹码</dt>
          <dd>{data ? fmt(data.chips) : "—"}</dd>
          <dt>当前筹码深度</dt>
          <dd>{data ? data.depth.toFixed(2) + " BB" : "—"}</dd>
          <dt>每手牌胜率</dt>
          <dd>
            {!data || data.win_rate === null
              ? "—"
              : (100 * data.win_rate).toFixed(1) + "%"}
          </dd>
          <dt>每手牌平均收益</dt>
          <dd>
            {!data || data.average === null
              ? "—"
              : (data.average > 0 ? "+" : "") +
                data.average.toFixed(2) +
                " BB/手"}
          </dd>
        </dl>
        {error && <p role="alert">无法读取当前席位</p>}
        {typeof identity === "object" ? (
          <div role="status" className="row revealed">
            <b>难度　{modes[identity.mode]}</b>
            <b>风格　{styles[identity.style]}</b>
          </div>
        ) : (
          <button
            className="wide"
            aria-busy={pending}
            aria-disabled={pending}
            onClick={({ currentTarget }) => showHidden(currentTarget)}
          >
            <Eye />
            {identity === "failed" ? "读取失败，点击重试" : "显示隐藏信息"}
          </button>
        )}
      </article>
    </ModalLayer>
  );
}
