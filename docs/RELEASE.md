River Club 是一款原创像素风单机德州扑克游戏。开一桌 2–8 人淘汰赛，与不同风格的电脑对手交手，赛后用起手牌热力图和逐步复盘回顾每个决定。默认玩法可以完全离线运行。

![River Club 八人桌河牌圈](https://raw.githubusercontent.com/ALLezSung/RiverClub/v0.2.3/docs/screenshots/river-1920.png)

## 这一版有什么变化

- **开局前选好对手。** 点「新游戏」就能调整上一次的配置。摇一次骰子，直接看到每位电脑的难度和打法。满意后点「开始游戏」。
- **每手结束自动保存。** 可在「游戏设置 → 存档」调整间隔或关闭。手动保存和自动保存共用一份进度，自己取的名字会保留。
- **完赛后留下名次。** 前三名获得金、银、铜杯，其余名次获得像素星章。在「加载存档」点「查看结果」即可回看全桌排名。出局后也能读档继续观战或快速结算。
- **深码下注更好调。** 滑块给常用金额留出更多空间，大额下注仍可直接拖到右侧。点「All in」后核对金额，再点原按钮确认，按 `Esc` 可取消。
- **牌桌操作更快。** 点座位上的像素 i 查看电脑表现。设置和行动记录跟主菜单一样轻快，提前摊牌时底栏只显示当前街次。
- **复盘不再逐步闪屏。** 自动播放、前后翻看和拖动进度时保持牌桌稳定。切回个人视角会立即收起隐藏底牌。

![继续比赛或查看完赛结果](https://raw.githubusercontent.com/ALLezSung/RiverClub/v0.2.3/docs/screenshots/saves.png)

## 下载与启动

**普通玩家只需选择下面一个 ZIP**，无需安装 Python 或 Node.js。Mac 可在「关于本机」查看芯片或处理器。

| 你的电脑 | 玩家下载 | 完整解压后双击 |
| --- | --- | --- |
| Windows 64 位 | [Windows x64](https://github.com/ALLezSung/RiverClub/releases/download/v0.2.3/River-Club-v0.2.3-Windows-x64.zip) | `Start.bat` |
| Mac · Apple 芯片 | [macOS arm64](https://github.com/ALLezSung/RiverClub/releases/download/v0.2.3/River-Club-v0.2.3-macOS-arm64.zip) | `Start.command` |
| Mac · Intel 处理器 | [macOS x64](https://github.com/ALLezSung/RiverClub/releases/download/v0.2.3/River-Club-v0.2.3-macOS-x64.zip) | `Start.command` |

解压到可写文件夹，双击启动并保留终端窗口。如果浏览器未自动打开，请访问 [本机牌桌](http://127.0.0.1:8765/)。推荐使用桌面浏览器，内容区至少 1280 × 720。

**Mac 首次启动**请使用系统归档实用工具解压以保留执行权限。发行包尚未使用 Apple Developer ID 签名或公证，系统可能阻止启动。核对来源和校验值后，请按 [Apple 的说明](https://support.apple.com/zh-cn/102445) 处理。

## 保存、升级和退出

一手中途想退出，请点击「保存游戏」并等到「已保存当前牌局」。关闭自动保存后，只有本场已有的存档会在整场结束时自动更新。退出时在启动窗口按 `Ctrl+C`，仅关网页不会停止服务。

升级前先停止旧版，备份启动文件旁的整个 `data/`，将副本放到新版启动文件旁。存档和档案都在 `data/river.db`。保留备份，勿公开数据或同时运行两个版本。只想回看某一手，结算时点「收藏本手」即可。

选用外部大模型才需要配置服务，调用可能收费。Windows 密钥与当前用户绑定，macOS 密钥仅在本次运行中保留。

## 校验与源码

下载 [SHA-256 清单](https://github.com/ALLezSung/RiverClub/releases/download/v0.2.3/River-Club-v0.2.3-SHA256.txt)，将命令输出与对应文件的 64 位摘要核对。请把文件名替换为实际下载的 ZIP 名称。

- Windows PowerShell　`Get-FileHash -Algorithm SHA256 .\River-Club-v0.2.3-Windows-x64.zip`
- macOS 终端　`shasum -a 256 River-Club-v0.2.3-macOS-arm64.zip`

开发者请优先使用[独立构建验证过的源码包](https://github.com/ALLezSung/RiverClub/releases/download/v0.2.3/River-Club-v0.2.3-source.zip)，参阅[贡献指南](https://github.com/ALLezSung/RiverClub/blob/v0.2.3/docs/CONTRIBUTING.md)。GitHub 自动生成的 Source code 也包含运行所需素材。重制音乐需要另行克隆仓库获取母带。
