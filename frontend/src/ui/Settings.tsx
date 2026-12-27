import { Plus, Check } from "lucide-react";
import type { Setting, Profile } from "../types";
import { modes } from "../types";

export function Settings({
  config,
  edit,
  initial,
  open,
  profiles,
  saveSettings,
}: {
  config: Setting;
  edit: (v: Setting) => void;
  initial: Setting;
  open: (key: string) => void;
  profiles: Profile[];
  saveSettings: () => void;
}) {
  const bots = config.bots;
  return (
    <>
      <section className="fields">
        <label>
          参与人数
          <select
            value={bots.length + 1}
            onChange={(e) =>
              edit({
                ...config,
                bots: Array.from(
                  { length: +e.target.value - 1 },
                  (_, i) => bots[i] || "normal",
                ),
              })
            }
          >
            {[2, 3, 4, 5, 6, 7, 8].map((n) => (
              <option key={n} value={n}>
                {n} 人
              </option>
            ))}
          </select>
        </label>
        <label>
          初始筹码
          <input
            type="number"
            min={2}
            max={100000000}
            value={config.stack || ""}
            onChange={(e) => edit({ ...config, stack: +e.target.value })}
          />
        </label>
        <label>
          小盲 / 大盲
          <select
            value={config.small}
            onChange={(e) => edit({ ...config, small: +e.target.value })}
          >
            {[1, 5, 10, 25, 50, 100, 200, 500, 1000, 2000, 5000].map((n) => (
              <option key={n} value={n}>
                {n} / {n * 2}
              </option>
            ))}
          </select>
        </label>
        <label>
          盲注模式
          <select
            value={config.interval === 0 ? "fixed" : "up"}
            onChange={(e) =>
              edit({ ...config, interval: e.target.value === "up" ? 20 : 0 })
            }
          >
            <option value="up">动态升盲</option>
            <option value="fixed">固定盲注</option>
          </select>
        </label>
        <label>
          升盲间隔（手）
          <input
            type="number"
            min="1"
            max="10000"
            disabled={config.interval === 0}
            value={
              config.interval === 0
                ? ""
                : config.interval === -1
                  ? ""
                  : config.interval
            }
            onChange={(e) =>
              edit({ ...config, interval: +e.target.value || -1 })
            }
          />
        </label>
      </section>
      <div className="between">
        <h3>电脑对手</h3>
        <button className="text" onClick={() => open("model")}>
          <Plus />
          添加模型
        </button>
      </div>
      <section className="bots">
        {bots.map((m, i) => (
          <label key={i}>
            <span>CPU 0{i + 1}</span>
            <select
              aria-label={"电脑 " + (i + 1)}
              value={m}
              onChange={(e) => {
                if (e.target.value === "ai") {
                  open("model");
                  return;
                }
                edit({
                  ...config,
                  bots: bots.map((v, j) => (i === j ? e.target.value : v)),
                });
              }}
            >
              {["easy", "normal", "hard"].map((v) => (
                <option key={v} value={v}>
                  {modes[v]}
                </option>
              ))}
              {profiles.map((p) => (
                <option key={p.id} value={"ai:" + p.id}>
                  AI · {p.name}
                </option>
              ))}
              <option value="ai">AI · 添加模型…</option>
            </select>
          </label>
        ))}
      </section>
      <div className="buttons">
        <button onClick={() => edit(initial)}>恢复默认</button>
        <button onClick={saveSettings} className="gold">
          <Check />
          保存设置
        </button>
      </div>
    </>
  );
}
