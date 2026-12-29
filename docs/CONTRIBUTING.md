# 参与 River Club

## 在本机运行

在项目根目录操作。推荐与 CI 一致的 CPython 3.14.10、Node.js 26.13.1 和 npm。功能测试使用 Microsoft Edge。可通过 uv 管理虚拟环境，或使用已有的 Python 与 pip。

```sh
python -m venv .venv
# macOS / Linux
source .venv/bin/activate
# Windows PowerShell 使用 .\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt -c requirements-runtime.lock
npm --prefix frontend ci --ignore-scripts
python -B -m scripts.launch --dev
```

开发时 Vite 在 `127.0.0.1:5173` 提供热更新，API 和 WebSocket 由 `127.0.0.1:8765` 提供。Windows 下也可用 `scripts/dev.bat`。前端生产构建使用 `npm --prefix frontend run build`，之后用 `python -B -m scripts.launch` 验证。不要同时启动多个实例。

调试时查看浏览器网络面板的 `/api/live`、版本和 `/api/health`。可将 `RIVER_DATA` 指向 `.review/dev-data` 隔离调试数据。勿在个人数据库上跑测试。遇到故障请提供平台、游戏版本、复现步骤和脱敏截图，禁止提交存档、密钥、模型请求或私人路径。

## 按改动选择测试

在已激活的开发环境运行统一入口。默认比较与 `origin/main` 的共同基点、暂存区、工作树及未跟踪文件。没有可靠差异信息时自动执行完整检查。使用 `--base` 指定基线，或用 `--plan` 先查看范围。

```sh
python -B scripts/check_project.py --plan
python -B scripts/check_project.py
python -B scripts/check_project.py --base HEAD --plan
python -B scripts/check_project.py --module saves
python -B scripts/check_project.py --level L3
```

| 级别 | 场景 | 执行内容 |
| --- | --- | --- |
| L1 | 文档和小改动 | 版本与链接、Ruff、Prettier、TypeScript 和快速测试 |
| L2 | 界面或模块 | 生产构建、相关单元测试及真实浏览器场景 |
| L3 | 存储、共享接口或发布 | 默认策略全部单测、策略证据、源码包、关键场景和受影响模块 |
| L4 | 核心规则、策略、统计或影响不明 | 加测旧策略、完整浏览器回归、独立审计和性能。稳定性按下表选取 |

试玩期间，如果前一次提交已经通过检查，可以用 `--base HEAD` 只验证本轮暂存、未暂存及新增文件。查看计划后去掉 `--plan` 执行。单模块可选 `saves`、`settings`、`career`、`table`、`media`、`session`。修改共享接口或准备提交时回到默认基线。PR 始终核对目标分支和待合并的完整差异。

## 稳定性与耗时

功能覆盖和资源风险分开判断，混合改动取较高风险。默认本机按差异做功能验证，计划中的 `PR only` 表示由 PR 自动执行一次稳定性检查。本机记录不能跳过 CI。离线排查可加 `--stability` 复现对应档位。显式 `--level L4` 或自动选择时缺少可靠 Git 基线，均在本机完成含专项稳定性的完整检查。

| 改动 | 稳定性 | 正常停止条件 |
| --- | --- | --- |
| 文案、像素图案、CSS、设置面板、详情按钮、发行文档 | 关闭 | 仍执行对应级别的单测、构建和界面检查 |
| 存档、下注、常规玩法等功能 | `short` | 7 轮，每轮 1 手并进入收藏复盘 |
| 渲染器、复盘、音频、计时器、连接与任务生命周期、未知风险 | `targeted` | 14 轮，每轮 2 手，另测复盘回退、首尾跳转和切回个人视角 |

每 7 轮遍历 2–8 人桌。在同一标签页返回主菜单后回收两次再采样。逐轮检查音频、动画帧、计时器、残留牌桌、连接、待保存请求、会话任务和浏览器错误。结束时核对生涯和收藏行数。保留堆内存 6 MiB、监听器 16 个、活动纹理 4 个和 WebGL 画布 2 个的增长上限，分别与第 2、7 轮对比。

同时比较最近 7 轮中首尾各 3 个样本的资源数量中位数。堆内存取最后 5 个样本的逐轮增量中位数，首次判断的预热线为 0.12 MiB/轮，第 14、21 轮为 0.06 MiB/轮。资源数量上升或堆增量达到阈值时再跑 7 轮，第 21 轮仍异常则失败。硬上限超标直接失败。超时或缺少样本不能算通过。

参数来自 Edge 159 的合成牌局。普通检查约 55 秒，专项约 181 秒。正常首轮座位遍历的堆增量均值为 0.21 MiB/轮，末段中位数为 0.075，第二次遍历降至 0.04。每轮故意保留约 128 KiB 时，三次判断分别为 0.195、0.165 和 0.135，最终虽只增长 3.56 MiB，仍能拦截。时间用于估算成本，不能替代轮次。排查更晚出现的问题时，可在本地生产构建上单独运行 `python -B -m tests.endurance_qa --seconds 1800 --hands 3`。Actions 不运行定时长测。

## CI 和报告

[只读检查](../.github/workflows/checks.yml)先核对 Git 归档和差异，再按需分配基础检查、牌桌、其他游戏场景和测量。每项测试只分配一次。独立审计用两个进程保留全部种子和断言。每个 Actions 作业限时最多 10 分钟，排队时间另计。计划失败、任一分组失败、跳过或超时都会阻止必需的 `checks` 通过。

本机结果见 `.review/checks.json`，合成截图及浏览器测量见 `.review/qa/`。本仓库内含稳定性检查的 L4 PR 和 [手动 L4](https://github.com/ALLezSung/RiverClub/actions/workflows/checks.yml) 会核对各组的提交、应用版本、前端构建及用例清单，生成 `River-Club-L4` 离线报告，保留 7 天。可直接打开其中的 HTML。重新生成时将制品解压到同一提交的 `.review/`，运行 `python -B -m scripts.release_report` 和 `python -B -m tests.report_qa`。报告会核对本次稳定性记录的 SHA-256 和通过标记。

`python -B -m tests.interaction_qa` 在生产构建上测事件到 DOM、双帧渲染机会、控件动画结束和服务器回执，记录中位数和 P95。请使用相同机器、浏览器、分辨率与样本数串行比较。各平台原生启动由[正式发行流程](发行.md)负责。

## 提交 Pull Request

提交代码前请确认有权按本项目的 [Apache-2.0](../LICENSE) 许可贡献。引入外部素材或依赖时注明来源与许可，更新[资源记录](资源.md)。

1. 同步最新 `main`，从它建立独立的 `feat/…`、`fix/…` 或 `docs/…` 分支。不要直接在主分支开发。
2. 先阅读[架构与兼容](架构与兼容.md)。保持改动聚焦，修复缺陷时增加复现测试。新增或移动文件需同步 `scripts/release_files.json` 和相关归档测试。
3. 复查 `git diff --check` 和 `git diff --cached`。用 `git var GIT_AUTHOR_IDENT` 和 `git var GIT_COMMITTER_IDENT` 核对两者均使用 GitHub noreply 邮箱，再提交，推送分支并向 `main` 发起 PR。
4. PR 写明动机、行为、测试及兼容风险。界面变化提供合成数据截图。关注只读 PR 检查，修复后追加提交。通过检查并完成审阅后优先 Squash Merge。不要重写已公开历史或移动发行标签。
