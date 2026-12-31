import { useEffect, useState } from "react";
import { Download, RefreshCw } from "lucide-react";
import { request } from "../types";
import { Dialog } from "./Dialog";

type Release = {
  current: string;
  latest: string;
  download: string | null;
};

export function Updates({ close }: { close: () => void }) {
  const [attempt, retry] = useState(0);
  const [release, set] = useState<Release>();
  const [failed, fail] = useState(false);
  useEffect(() => {
    let live = true;
    request<Release>("updates", {})
      .then((info) => {
        if (live) set(info);
      })
      .catch(() => {
        if (live) fail(true);
      });
    return () => {
      live = false;
    };
  }, [attempt]);

  const title = release?.download ? "发现新版本" : "检查更新";
  return (
    <Dialog kind="updates" title={title} icon={<RefreshCw />} close={close}>
      <div role="status">
        {release ? (
          <>
            <dl>
              <dt>当前版本</dt>
              <dd>v{release.current}</dd>
              <dt>最新版本</dt>
              <dd>v{release.latest}</dd>
            </dl>
            {!release.download && (
              <p>
                {release.current === release.latest
                  ? "已是最新版本"
                  : "当前版本高于最新正式版"}
              </p>
            )}
          </>
        ) : (
          <p>{failed ? "暂时无法检查更新，请稍后重试。" : "正在检查更新…"}</p>
        )}
      </div>
      <div className="buttons">
        <button onClick={close}>
          {release?.download ? "稍后再说" : "关闭"}
        </button>
        {release?.download && (
          <a
            className="gold"
            href={release.download}
            rel="noopener noreferrer"
            target="_blank"
          >
            <Download />
            下载新版
          </a>
        )}
        {failed && (
          <button
            className="gold"
            onClick={() => {
              fail(false);
              retry((n) => n + 1);
            }}
          >
            重试
          </button>
        )}
      </div>
    </Dialog>
  );
}
