import { Plus } from "lucide-react";
import type { Setting, Profile } from "../types";
import { styles, modes } from "../types";
import { IconButton } from "./IconButton";

const localModes = ["easy", "normal", "hard"];
const localStyles = Object.keys(styles).filter((key) => key !== "random");
function roll(options: string[]) {
  return options[Math.floor(Math.random() * options.length)];
}

function cpuLabel(index: number, field: "难度" | "风格") {
  const title = `电脑 ${index + 1} ${field}`;
  return { title, "aria-label": title };
}

function PixelDie() {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 16 16"
      shapeRendering="crispEdges"
      fill="none"
    >
      <path fill="#231633" d="M2 0h12v2h2v12h-2v2H2v-2H0V2h2z" />
      <path fill="#bc6342" d="M2 1h12v1h1v11h-1v2H2v-1H1V2h1z" />
      <path fill="#ffcd64" d="M2 1h12v1h1v10h-2v1H2v-1H1V2h1z" />
      <path fill="#fff2bf" d="M2 1h11v1H2v9H1V2h1z" />
      <path
        fill="#49243a"
        d="M3 3h2v2H3zM11 3h2v2h-2zM7 6h2v2H7zM3 9h2v2H3zM11 9h2v2h-2z"
      />
    </svg>
  );
}

export function Settings({
  config,
  edit,
  addModel,
  profiles,
}: {
  config: Setting;
  edit: (v: Setting) => void;
  addModel: (seat?: number) => void;
  profiles: Profile[];
}) {
  const bots = config.bots;
  // A migrated game may use an earlier custom blind outside today's presets.
  const blinds = [1, 5, 10, 25, 50, 100, 200, 500, 1000, 2000, 5000];
  if (!blinds.includes(config.small)) blinds.push(config.small);
  return (
    <div className="settings-fields">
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
      <div className="bot-tools">
        <h3>电脑对手</h3>
        <IconButton
          className="randomize"
          title="全部随机"
          onClick={() =>
            edit({
              ...config,
              bots: bots.map(() => roll(localModes)),
              styles: bots.map(() => roll(localStyles)),
            })
          }
        >
          <PixelDie />
        </IconButton>
        <button className="add-model" onClick={() => addModel()}>
          <Plus />
          添加模型
        </button>
      </div>
      <section className="bots">
        {bots.map((m, i) => (
          <div className="cpu" key={i}>
            <span>CPU 0{i + 1}</span>
            <select
              {...cpuLabel(i, "难度")}
              value={m}
              onChange={(e) => {
                if (e.target.value === "ai") {
                  addModel(i);
                  return;
                }
                edit({
                  ...config,
                  bots: bots.map((v, j) => (i === j ? e.target.value : v)),
                });
              }}
            >
              {["random", ...localModes].map((v) => (
                <option key={v} value={v}>
                  {modes[v]}
                </option>
              ))}
              {profiles.map((p) => (
                <option key={p.id} value={"ai:" + p.id}>
                  AI · {p.name}
                </option>
              ))}
              {m.startsWith("ai:") &&
                !profiles.some((p) => "ai:" + p.id === m) && (
                  <option value={m} disabled>
                    AI · 模型已失效
                  </option>
                )}
              <option value="ai">AI · 添加模型…</option>
            </select>
            <select
              {...cpuLabel(i, "风格")}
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
    </div>
  );
}
