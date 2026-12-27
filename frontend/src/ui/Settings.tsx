import { Plus, Check } from "lucide-react";
import type { Setting, Profile } from "../types";
import { styles, modes } from "../types";

export function Settings({
  config,
  edit,
  initial,
  addModel,
  profiles,
  saveSettings,
}: {
  config: Setting;
  edit: (v: Setting) => void;
  initial: Setting;
  addModel: () => void;
  profiles: Profile[];
  saveSettings: () => void;
}) {
  const bots = config.bots;
  // A migrated game may use an earlier custom blind outside today's presets.
  const blinds = [1, 5, 10, 25, 50, 100, 200, 500, 1000, 2000, 5000];
  if (!blinds.includes(config.small)) blinds.push(config.small);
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
                styles: Array.from(
                  { length: +e.target.value - 1 },
                  (_, i) => config.styles[i] || "random",
                ),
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
            {blinds
              .sort((a, b) => a - b)
              .map((n) => (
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
        <button
          className="text"
          type="button"
          onClick={() =>
            edit({
              ...config,
              bots: bots.map(() => "random"),
              styles: bots.map(() => "random"),
            })
          }
        >
          全部随机
        </button>
        <select
          className="set-all"
          aria-label="统一难度"
          value=""
          onChange={(e) =>
            edit({ ...config, bots: bots.map(() => e.target.value) })
          }
        >
          <option value="" disabled>
            统一难度
          </option>
          {Object.keys(modes)
            .filter((m) => m !== "ai" && m !== "human")
            .map((m) => (
              <option key={m} value={m}>
                {modes[m]}
              </option>
            ))}
          {profiles.map((p) => (
            <option key={p.id} value={"ai:" + p.id}>
              AI · {p.name}
            </option>
          ))}
        </select>
        <button className="text" onClick={addModel}>
          <Plus />
          添加模型
        </button>
      </div>
      <section className="bots">
        {bots.map((m, i) => (
          <div className="cpu" key={i}>
            <span>CPU 0{i + 1}</span>
            <select
              aria-label={"电脑 " + (i + 1) + " 难度"}
              value={m}
              onChange={(e) => {
                if (e.target.value === "ai") {
                  addModel();
                  return;
                }
                edit({
                  ...config,
                  bots: bots.map((v, j) => (i === j ? e.target.value : v)),
                });
              }}
            >
              {["random", "easy", "normal", "hard"].map((v) => (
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
            <select
              aria-label={"电脑 " + (i + 1) + " 风格"}
              value={config.styles[i]}
              onChange={(e) =>
                edit({
                  ...config,
                  styles: config.styles.map((v, j) =>
                    i === j ? e.target.value : v,
                  ),
                })
              }
            >
              {Object.entries(styles).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
          </div>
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
