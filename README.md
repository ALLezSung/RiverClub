# River Club · 霓虹德州 v0.2.1

原创像素风单机德州扑克。2–8 人桌，支持本地对手、可选的大模型席位、存读档、个人统计与收藏复盘。

## 下载 v0.2.1

**普通玩家**请选择对应系统的发行包，无需安装 Python 或 Node.js。Mac 可在「关于本机」中确认芯片或处理器类型。

| 电脑 | 下载 | 完整解压后双击 |
| --- | --- | --- |
| Windows 64 位 | [Windows x64](https://github.com/ALLezSung/RiverClub/releases/download/v0.2.1/River-Club-v0.2.1-Windows-x64.zip) | `Start.bat` |
| Mac · Apple 芯片 | [macOS arm64](https://github.com/ALLezSung/RiverClub/releases/download/v0.2.1/River-Club-v0.2.1-macOS-arm64.zip) | `Start.command` |
| Mac · Intel 芯片 | [macOS x64](https://github.com/ALLezSung/RiverClub/releases/download/v0.2.1/River-Club-v0.2.1-macOS-x64.zip) | `Start.command` |

[正式发布页](https://github.com/ALLezSung/RiverClub/releases/tag/v0.2.1) · [SHA-256 校验清单](https://github.com/ALLezSung/RiverClub/releases/download/v0.2.1/River-Club-v0.2.1-SHA256.txt) · [开发者源码包](https://github.com/ALLezSung/RiverClub/releases/download/v0.2.1/River-Club-v0.2.1-source.zip) · [更新记录](CHANGELOG.md)

**开发者**优先下载经过独立构建验证的自定义源码包，或通过 Git 克隆项目。GitHub 自动生成的 ZIP、TAR.GZ 也可从源码构建。只有 Git 检出包含重制音乐需要的原始母带。

## 开始游戏

- 将整个 ZIP 解压到可写目录，双击表中的启动文件。保留启动窗口，浏览器会自动打开[本机牌桌](http://127.0.0.1:8765/)。详见[玩家说明](docs/玩家说明.txt)。
- macOS 请使用系统归档实用工具解压。发行包未使用 Apple Developer ID 签名或公证，首次打开可能受到系统限制。请核对来源和哈希，参阅[启动与校验说明](docs/RELEASE.md)。
- Windows 开发目录的 [Start.bat](Start.bat) 会在首次缺少前端成品时构建。项目本机工作目录为 `D:\DeskBox\Files\proj\Poker`，沿用原有 `.venv` 和 `data/river.db`。
- 推荐桌面横屏 1920 × 1080，最小完整内容区 1280 × 720。可以全屏或缩小浏览器页面比例。
- **退出前**点「保存游戏」，看到「已保存当前牌局」再关闭。在启动窗口按 Ctrl+C。不同目录的游戏各有数据库，切换版本先停止旧服务。若 8765 端口已有 River Club，启动器会打开该实例。开发目录可使用 `.\scripts\stop.ps1` 确认并停止当前实例。

[本版验收](docs/验收-v0.2.1.md) · [打包与发布](docs/发行.md) · [本次体验优化与实测](docs/体验优化.md) · [逐项代码审查](docs/代码审查.md) · [原始开发计划](docs/plan.md) · [完整测试记录](docs/验收记录.md) · [策略评估](STRATEGY.md) · [统计口径](docs/统计口径.md) · [架构与兼容](docs/架构与兼容.md) · [美术、声音与许可](docs/资源.md)

## 第一场比赛

1. 点「新游戏」即可开始。默认一名玩家、五名普通难度电脑，风格各自随机。起始筹码 20,000，盲注 100/200，每 20 手升盲。庄位随机。
2. 「游戏设置 → 游戏」可设 2–8 人、筹码、盲注、固定或动态升盲、各席的难度和风格。点像素骰子把所有电脑的难度和风格设为随机，也可逐席调整。点击「保存设置」，下一场生效。随机难度只抽简单、普通或困难。难度与风格在开赛时各抽一次，读档沿用本场结果。
3. 你的角色在左下，手牌在右下。悬停手牌或公共牌可放大，悬停筹码可查看各面额的实际数量。灰紫头像表示本手弃牌，玫红骷髅表示已淘汰。右上角依次是静音、设置、保存、返回主菜单。
4. 点电脑的 ⓘ 看余额、BB 深度、本场每手胜率与平均收益。点「显示隐藏信息」可查看难度与风格，关窗后自动收起。右下角「行动记录」可查当手下注与分池。
5. 提前全下且无人再有决策时，逐街公布权益和公共牌。点击「跳过演出」直接看结果。有人全下而其他人仍可下注时，正常继续。出局后可观战、快速结算或返回菜单。快速结算跳过演出和停顿，AI 席临时使用本地困难策略。
6. 结算时点「收藏本手」，包括比赛最后一手。回到「玩家档案 → 历史对局」可改名、逐步复盘、随时切换全知。收藏只保存这一手，继续整场比赛请用「保存游戏」。

## 下注操作

底栏只开放合法动作。Call 显示本次要补的筹码。加注框填写**本街目标总额**，Raise 或 Bet 按钮下另列新增投入。「MIN」选最小合法金额。「½ POT」「¾ POT」「POT」按补跟注后的底池计算加注增量，再限制在合法范围内。

拖动滑块接近刻度时，会吸附到大盲的整数倍。方向键跳到相邻刻度，Shift 加方向键逐枚微调，Home 和 End 到达两端。手动输入保留精确值，非法金额禁止提交。点击独立的「All in」或把目标加到全下后提交，都需要再次确认。

## 偏好、档案与本地数据

「效果」可以切换红黑或四色牌、0.5× 至 2× 速度，分别控制装饰性特效、屏幕震动和 CRT。「音效」分别控制主音量、音乐、游戏音效和 UI 音效。两页即时生效并记住设置。对局和复盘的背景固定。持续掉帧时牌桌临时简化粒子与辉光，画面稳定后自动恢复。首次点击或按键后启声。失焦时本窗口暂时静音，切回后不会补播已经发生的动作。

「玩家档案」含生涯总览、行为分析、起手牌和历史对局。起手牌可切换主动入池率、每手牌胜率、平均收益和总收益。每手牌胜率用该起手牌整手净盈利的手数除以实际参与手数，平局计入分母，无样本显示「—」。只结算玩家实际参与的手，未收藏手牌只累加计数。生涯页可导出 CSV。清空统计经过两次确认，保留收藏、存档、模型和游戏设置。

游戏只监听本机回环地址。同一服务的窗口共享一场比赛。关闭所有窗口后电脑不再开始下一次正常行动，已开始的行动或待保存任务仍可完成。**手动存档是恢复比赛进度的依据**。旧版可验证的 v1、v2 存档按原记录加载，新建快照为 v3。读入已结算手牌不会再入账，读入未完手牌并重新打完会计入一次新的实际经历。

数据默认存储在 `data/river.db`。请勿把数据库发给他人或提交到代码仓库。它含存档的底牌及牌序、收藏与模型配置。备份时先停止服务，再复制整个 `data` 文件夹。临时环境可用 `RIVER_DATA` 指向其他数据目录。

若游戏提示统计损坏，可先保存当前牌局，退出服务并备份 `data`。重启后在「玩家档案 → 生涯总览」处理。只有确认无需原有统计时才选择清空，并完成两次确认。这个操作保留游戏存档、收藏、模型和偏好。遇到较新版本的档案，请改用兼容版本打开。

## 规则和电脑

本局为无前注、无重新买入的无限注淘汰赛，采用项目约定的 **每街 5-bet 封顶**，单挑相同。翻前大盲或翻后第一笔下注算第 1 注。之后只有完整加注增加计数。最小加注沿用上一完整增量。连续短码全下须对每个已行动者单独判断累计涨幅是否重开加注权。可以 Check 时禁止 Fold。无人匹配部分退还，按各层资格分池，平分彩池中的奇数筹码从庄左起顺时针分配。同手淘汰按开手筹码排序，相同则并列。

本地默认 `river-mccfr-v2`。三档难度分别调整计算预算、范围精度和决策偏好。风格有均衡、极紧、紧凶、松凶、紧弱、松弱、跟注站、疯狂。近似策略用于休闲对局与复盘参考，未求解多人无限注完整均衡。旧版表和实现可独立恢复，详见[对照报告](STRATEGY.md)。

## 可选模型

普通游戏不需要网络或密钥。在「游戏设置 → 游戏 → 添加模型」填写配置名称、Base URL、Model ID 和可选的 API Key。支持 OpenAI 兼容 Chat Completions。Base URL 应截止到服务前缀，例如 `https://example.com/v1`，程序追加 `/chat/completions`。可使用本机 HTTP，远端使用 HTTPS。测试连接和选择 AI 可能产生实际费用，请先核对目标服务。保存配置后为每个 AI 席单独选择模型。

每次决策只提供该席手牌、其风格、公开行动、公共局面与合法金额约束。[提示模板](backend/poker/agents/model.py)要求返回单条 JSON。超时、网络异常、格式错误或动作非法时过牌或弃牌。12 秒总时限不因动画倍速和存档延长。Windows 下用当前用户的 DPAPI 保护密钥。换用户或换机时需重新配置可用凭据。

## 本机项目目录

本机开发、测试和打包统一在 `D:\DeskBox\Files\proj\Poker` 下进行。开发计划以 [docs/plan.md](docs/plan.md) 为准。请在此目录打开终端或 IDE。解压发行包的玩家依旧可以在其他可写位置独立运行。

| 目录 | 用途 | 版本管理与发布 |
| --- | --- | --- |
| `docs/`、`training/reports/` | 开发计划、验收资料、策略评估和测量记录 | 随源码提交并发布 |
| `assets/masters/` | 四份用于重制声音的 WAV 母带 | 仅指定的四份进入 Git，所有发行包都排除母带 |
| `frontend/public/audio/` | 游戏所用的四份 WAV 和采样清单 | 随源码提交，构建时复制到 `frontend/dist/audio/` |
| `.venv/`、`frontend/node_modules/` | 开发环境和依赖 | 仅本机保留 |
| `data/`、`.backup/` | 个人数据库和本机历史备份 | 不提交、不发布，清理临时文件时保留 |
| `.review/` | 测试数据、截图、独立构建和验收副本 | 仅临时使用，保留需要的结果后再清理 |
| `frontend/dist/`、`release/` | 本机前端成品、发行 ZIP 与 SHA-256 清单 | 不提交。只有玩家包内置前端成品 |
| `docs/screenshots/` | 发布页截图与本机截图 | 仅 `river-1920.png` 随 Git 保留。原始截图与可重建的离线 HTML 报告不进源码归档 |

请用 [打包脚本](scripts/package_release.py) 生成发行包。直接压缩工作目录会混入个人数据和开发素材。历史差异包依赖 Git 提交 `f8091ce`，恢复前请阅读本机 `.backup/README.md` 和[恢复说明](docs/架构与兼容.md#历史差异备份)。

## 源码开发

版本源是 [VERSION](VERSION)。执行 `python -B -m scripts.release_version` 可核对前端依赖清单、版本和下载链接。升级步骤与归档自检见[发行指南](docs/发行.md)。

已验证 Python 3.14.10、Node.js 26 和 npm 12。源码包没有 Python 运行时，首次安装依赖需要本地缓存或网络。可使用 uv，也可由 `scripts\setup.bat` 回退到 python 和 pip。修改前端后记得重新构建，启动脚本只会在缺少成品时自动构建。

~~~powershell
.\scripts\setup.bat
uv pip install --python .venv\Scripts\python.exe -r requirements-dev.txt -c requirements-runtime.lock
Push-Location frontend
npm.cmd ci --no-audit --no-fund
npm.cmd run build
Pop-Location
.\.venv\Scripts\python.exe -B scripts\check_project.py --browser --audit
~~~

[检查脚本](scripts/check_project.py) 默认核对格式、类型、前端构建、第三方许可、两版策略回归和策略报告。`--browser` 增加 Edge 界面、声音、同步与本地模拟模型测试，`--audit` 增加下注权、分池、预训练表、策略成本和统计分母独立验算。完整运行需数分钟。常规浏览器测试和临时验证默认写入项目内的 `.review`。发布包保存在 `release`，两者都不进入 Git。[体验优化记录](docs/体验优化.md#如何复核)列出了半小时连续运行、独立性能测试、截图和离线报告的复核步骤。

- [scripts/api.bat](scripts/api.bat) 只启动 FastAPI 并监视后端变化。
- [scripts/dev.bat](scripts/dev.bat) 同时启动 Vite 和热更新后端，开发入口为 [127.0.0.1:5173](http://127.0.0.1:5173/)。先保存并停止已有服务。
- [scripts/package_release.py](scripts/package_release.py) 为开发者和各平台玩家分开打包。命令、脚本职责、自动构建与 GitHub Releases 见[发行指南](docs/发行.md)。
