# River Club · 霓虹德州 v0.2.3

[![GitHub Release](https://img.shields.io/github/v/release/ALLezSung/RiverClub?label=River%20Club&color=7653ac)](https://github.com/ALLezSung/RiverClub/releases/latest)
[![发行构建](https://github.com/ALLezSung/RiverClub/actions/workflows/release.yml/badge.svg?event=push)](https://github.com/ALLezSung/RiverClub/actions/workflows/release.yml)

**一张霓虹牌桌，一场离线德州扑克淘汰赛。** 和 1–7 位电脑对手同桌，在像素夜色中追到河牌。比赛进度自动保存，关键手牌可以收藏，赛后逐步回看。

[下载最新版](https://github.com/ALLezSung/RiverClub/releases/latest) · [开始游戏](#开始游戏) · [从源码运行](#从源码运行) · [更新记录](docs/CHANGELOG.md)

![八人桌河牌圈，手牌、底池与下注区](docs/screenshots/river-1920.png)

## 下载

玩家只需下载一个 ZIP，包内已带运行环境。Mac 请在「关于本机」查看芯片或处理器。

| 你的电脑 | 玩家下载 | 完整解压后双击 |
| --- | --- | --- |
| Windows 64 位 | [Windows x64](https://github.com/ALLezSung/RiverClub/releases/download/v0.2.3/River-Club-v0.2.3-Windows-x64.zip) | `Start.bat` |
| Mac · Apple 芯片 | [macOS arm64](https://github.com/ALLezSung/RiverClub/releases/download/v0.2.3/River-Club-v0.2.3-macOS-arm64.zip) | `Start.command` |
| Mac · Intel 处理器 | [macOS x64](https://github.com/ALLezSung/RiverClub/releases/download/v0.2.3/River-Club-v0.2.3-macOS-x64.zip) | `Start.command` |

[SHA-256 清单](https://github.com/ALLezSung/RiverClub/releases/download/v0.2.3/River-Club-v0.2.3-SHA256.txt) · [校验和启动帮助](https://github.com/ALLezSung/RiverClub/releases/tag/v0.2.3) · [开发者源码包](https://github.com/ALLezSung/RiverClub/releases/download/v0.2.3/River-Club-v0.2.3-source.zip)

## 开始游戏

1. 将整个 ZIP 解压到可写的文件夹，双击对应入口。保留启动窗口，浏览器会打开[本机牌桌](http://127.0.0.1:8765/)。建议桌面横屏，内容区至少 1280 × 720。
2. 点击「新游戏」，调整人数、筹码、盲注和电脑对手，点「开始游戏」上桌。下次会沿用这次配置。首次默认六人、每人 20,000 筹码，盲注 100/200，每 20 手升盲。
3. 底栏显示可选行动。跟注额是这次要补的筹码，加注框填写本街目标总额。深码时滑块前段更精细，靠近大盲刻度会吸附。也可直接输入金额。点「All in」后，原按钮会显示「确认全下」和投入金额。再点一次提交，按 `Esc` 取消。
4. 默认每手结算后保存。想在一手中途退出，请点击右上角的保存图标，等到「已保存当前牌局」再在启动窗口按 `Ctrl+C`。仅关闭网页时服务仍在运行。

macOS 请用系统归档实用工具解压。发行包尚未使用 Apple Developer ID 签名或公证。系统若阻止启动，请先核对来源和校验值，再参阅 [Apple 支持](https://support.apple.com/zh-cn/102445)。

## 在牌桌上

- **看牌和读桌**　原创像素牌面可切换经典红黑和四色。悬停放大手牌、公共牌或查看筹码面额。提前全下时逐街揭牌，显示摊牌权益与分池结果。
- **认识对手**　点骰子，立即从三档本地难度和八种打法中为每个座位抽取组合。可以逐席微调，骰子不会选中付费模型。出局后可观战或快速结算。
- **复盘关键决策**　在结算时点「收藏本手」。到「玩家档案 → 历史对局」逐步重放，切换全知视角，查看当时的跟注赔率、权益和策略参考。
- **回顾长期表现**　按位置、筹码深度和街次分析行动。起手牌热力图提供入池率、胜率及收益。生涯统计可导出 CSV，详见[统计口径](docs/统计口径.md)。

### 存档与升级

在「游戏设置 → 存档」可把自动保存间隔调为 1–100 手。开启时，出局和比赛结束都会保存。关闭后请手动保存，整场结束时仍会更新本场已有的存档。

手动保存、自动保存和读档续玩都更新同一份进度，保留你取的名字。另开新游戏会创建独立进度。完赛后，前三名获得金、银、铜杯，其余名次获得像素星章。点「查看结果」可回看全桌排名。存档可以改名或删除，统计与收藏不受影响。

![从上次保存处继续，或点已完赛的存档查看最终排名](docs/screenshots/saves.png)

数据保存在启动文件旁的 `data/river.db`。升级前先停止旧版，备份整个 `data/`，把副本放到新版启动文件旁。保留原备份，勿用两个版本同时操作同一个目录。数据库包含底牌、牌序和模型配置，请勿上传。

### 规则与策略

采用无前注、无再买入的无限注淘汰赛，加上**每街 5-bet 封顶**的自定义规则，单挑同样适用。翻前大盲或翻后首次下注算第 1 注，此后完整加注才增加计数。短码全下可能累计重开加注权。可以过牌时不能弃牌。

本地电脑结合预训练策略表、抽样权益和对手范围决策。近似 GTO 只在简化的局面中求解，多人整场没有均衡或收益保证。可查看[策略模型与对照数据](docs/STRATEGY.md)。

### 可选的大模型对手

在「新游戏 → 添加模型」填写兼容 OpenAI 协议的 Base URL、Model ID 和所需密钥。可为每个 AI 席位分别选择模型。请只使用可信的服务，测试连接和对局调用可能产生费用。模型只收到该席位可见的牌局信息。超时或无效响应时自动过牌或弃牌，快速结算使用本地困难策略。

Windows 密钥由当前用户账户保护，macOS 只在本次运行期间保留。普通电脑对手与复盘无需模型服务。游戏只供本机单人娱乐，筹码没有现金价值。

## 从源码运行

建议克隆仓库，或下载上方经过独立构建验证的开发者源码包。使用 Python 3.14、Node.js 和 npm，在已激活的空虚拟环境中运行以下命令。

```sh
python -m pip install -r requirements-dev.txt -c requirements-runtime.lock
npm --prefix frontend ci --ignore-scripts
npm --prefix frontend run build
python -B -m scripts.launch
```

[开发与贡献](docs/CONTRIBUTING.md) · [架构、接口和数据](docs/架构与兼容.md) · [构建与发布](docs/发行.md) · [资源制作](docs/资源.md)

## 许可与资源

© 2026 ALLezSung。原创代码采用 [Apache-2.0](LICENSE)，包括程序化绘制的扑克牌和夜景代码。再分发时请保留许可和[署名声明](NOTICE)，并标明对文件的修改。

独立音频、原始母带、截图和商标不在上述授权范围内。依赖与字体的许可见[第三方清单](licenses/third-party/README.md)。像素绘图与音频来源、制作流程和使用说明见[资源记录](docs/资源.md)。
