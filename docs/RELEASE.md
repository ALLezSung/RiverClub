River Club 是一款原创像素风单机德州扑克游戏。开一桌 2–8 人淘汰赛，与不同风格的电脑对手交手，赛后用起手牌热力图和逐步复盘回顾每个决定。默认玩法可以完全离线运行。

![River Club 八人桌河牌圈](https://raw.githubusercontent.com/ALLezSung/RiverClub/v0.2.2/docs/screenshots/river-1920.png)

## 这一版有什么变化

- **一场比赛，一条进度。** 首次保存会创建存档，之后保存会更新同一条。载入旧档继续打也一样。另开新游戏不会覆盖上一场。
- **存档可以改名和删除了。** 默认名称跟随手数和盲注，自定义名称会保留。删除前会显示要删除的存档，收藏与统计不受影响。
- **菜单操作更跟手。** 设置、档案和存档共用连续的夜景。分页和列表减少了等待，音量拖动即时试听。牌桌和复盘仍然使用静态背景。

![载入、重命名和删除存档](https://raw.githubusercontent.com/ALLezSung/RiverClub/v0.2.2/docs/screenshots/saves.png)

## 下载与启动

**普通玩家只需选择下面一个 ZIP**，无需安装 Python 或 Node.js。Mac 可在「关于本机」查看芯片或处理器。

| 你的电脑 | 玩家下载 | 完整解压后双击 |
| --- | --- | --- |
| Windows 64 位 | [Windows x64](https://github.com/ALLezSung/RiverClub/releases/download/v0.2.2/River-Club-v0.2.2-Windows-x64.zip) | `Start.bat` |
| Mac · Apple 芯片 | [macOS arm64](https://github.com/ALLezSung/RiverClub/releases/download/v0.2.2/River-Club-v0.2.2-macOS-arm64.zip) | `Start.command` |
| Mac · Intel 处理器 | [macOS x64](https://github.com/ALLezSung/RiverClub/releases/download/v0.2.2/River-Club-v0.2.2-macOS-x64.zip) | `Start.command` |

解压到可写文件夹，双击启动并保留终端窗口。如果浏览器未自动打开，请访问 [本机牌桌](http://127.0.0.1:8765/)。推荐使用桌面浏览器，内容区至少 1280 × 720。

**Mac 首次启动**请使用系统归档实用工具解压以保留执行权限。发行包尚未使用 Apple Developer ID 签名或公证，系统可能阻止启动。核对来源和校验值后，请按 [Apple 的说明](https://support.apple.com/zh-cn/102445) 处理。

## 保存、升级和退出

点击「保存游戏」，若 AI 正在思考，请等到「已保存当前牌局」。退出时在启动窗口按 `Ctrl+C`，仅关网页不会停止服务。

升级前先停止旧版，备份启动文件旁的整个 `data/`，将副本放到新版启动文件旁。存档和档案都在 `data/river.db`。保留备份，勿公开数据或同时运行两个版本。只想回看某一手，结算时点「收藏本手」即可。

选用外部大模型才需要配置服务，调用可能收费。Windows 密钥与当前用户绑定，macOS 密钥仅在本次运行中保留。

## 校验与源码

下载 [SHA-256 清单](https://github.com/ALLezSung/RiverClub/releases/download/v0.2.2/River-Club-v0.2.2-SHA256.txt)，将命令输出与对应文件的 64 位摘要核对。请把文件名替换为实际下载的 ZIP 名称。

- Windows PowerShell　`Get-FileHash -Algorithm SHA256 .\River-Club-v0.2.2-Windows-x64.zip`
- macOS 终端　`shasum -a 256 River-Club-v0.2.2-macOS-arm64.zip`

开发者请优先使用[独立构建验证过的源码包](https://github.com/ALLezSung/RiverClub/releases/download/v0.2.2/River-Club-v0.2.2-source.zip)，参阅[贡献指南](https://github.com/ALLezSung/RiverClub/blob/v0.2.2/CONTRIBUTING.md)。GitHub 自动生成的 Source code 也包含运行所需素材。重制音乐需要另行克隆仓库获取母带。
