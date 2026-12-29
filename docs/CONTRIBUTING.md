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
python -B scripts/check_project.py --module saves
python -B scripts/check_project.py --level L3
```

| 级别 | 场景 | 执行内容 |
| --- | --- | --- |
| L1 | 文档和小改动 | 版本与链接、Ruff、Prettier、TypeScript 和快速测试 |
| L2 | 界面或模块 | 生产构建、相关单元测试及真实浏览器场景 |
| L3 | 存储、共享接口或发布 | 默认策略全部单测、策略证据、源码包、关键场景和受影响模块 |
| L4 | 核心规则、策略、统计或影响不明 | 加测旧策略、完整浏览器回归、独立审计、性能和 30 分钟稳定性 |

显式 `--level L1` 至 `--level L4` 用于本机核对。`--module` 可选 `saves`、`settings`、`career`、`table`、`media`、`session`。修改共享接口时用自动选择，避免漏测其他模块。完整检查也可在 [Actions](https://github.com/ALLezSung/RiverClub/actions/workflows/checks.yml) 手动触发。各平台原生启动由[正式发行流程](发行.md)负责。

本机结果见 `.review/checks.json`，合成截图及浏览器测量见 `.review/qa/`。`python -B -m tests.interaction_qa` 在生产构建上测事件到 DOM、双帧渲染机会、控件动画结束和服务器回执，记录中位数和 P95。应使用相同机器、浏览器、分辨率与样本数串行比较。手动 L4 的合成数据制品 `River-Club-L4` 保留 7 天，下载后解压到同一提交的 `.review/`。完整检查通过后可用 `python -B -m scripts.release_report` 生成本地离线报告，再运行 `python -B -m tests.report_qa`。

## 提交 Pull Request

提交代码前请确认有权按本项目的 [Apache-2.0](../LICENSE) 许可贡献。引入外部素材或依赖时注明来源与许可，更新[资源记录](资源.md)。

1. 同步最新 `main`，从它建立独立的 `feat/…`、`fix/…` 或 `docs/…` 分支。不要直接在主分支开发。
2. 先阅读[架构与兼容](架构与兼容.md)。保持改动聚焦，修复缺陷时增加复现测试。新增或移动文件需同步 `scripts/release_files.json` 和相关归档测试。
3. 复查 `git diff --check` 和 `git diff --cached`。用 `git var GIT_AUTHOR_IDENT` 和 `git var GIT_COMMITTER_IDENT` 核对两者均使用 GitHub noreply 邮箱，再提交，推送分支并向 `main` 发起 PR。
4. PR 写明动机、行为、测试及兼容风险。界面变化提供合成数据截图。关注只读 PR 检查，修复后追加提交。通过检查并完成审阅后优先 Squash Merge。不要重写已公开历史或移动发行标签。
