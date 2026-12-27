River Club 是一款原创像素风单机德州扑克游戏。你可以开一桌 2–8 人的淘汰赛，自选对手、盲注和筹码。默认对手在本机决策，断网也能玩。

![八人桌河牌圈，悬停放大公共牌](https://raw.githubusercontent.com/ALLezSung/RiverClub/v0.2.1/docs/screenshots/river-1920.png)

## 下载与启动

**玩家请按电脑型号选择一个发行包**，无需安装 Python 或 Node.js。Mac 用户可在苹果菜单的「关于本机」中查看芯片或处理器。

| 电脑 | 下载 | 完整解压后双击 |
| --- | --- | --- |
| Windows 64 位 | [Windows x64](https://github.com/ALLezSung/RiverClub/releases/download/v0.2.1/River-Club-v0.2.1-Windows-x64.zip) | `Start.bat` |
| Mac · Apple 芯片 | [macOS arm64](https://github.com/ALLezSung/RiverClub/releases/download/v0.2.1/River-Club-v0.2.1-macOS-arm64.zip) | `Start.command` |
| Mac · Intel 芯片 | [macOS x64](https://github.com/ALLezSung/RiverClub/releases/download/v0.2.1/River-Club-v0.2.1-macOS-x64.zip) | `Start.command` |

将整个 ZIP 解压到可写文件夹。保留启动窗口，游戏会在默认浏览器中打开。如果没有自动打开，请在地址栏输入 `http://127.0.0.1:8765/`。推荐桌面横屏，浏览器内容区至少 1280 × 720。

**Mac 用户**请使用系统自带的归档实用工具解压，以保留启动权限。发行包未使用 Apple Developer ID 签名，也未经过 Apple 公证。若首次启动提示无法验证开发者，请先核对来源和校验值。确认可信后，可按 [Apple 的说明](https://support.apple.com/zh-cn/102445)在「系统设置 → 隐私与安全性」查看「仍要打开」选项。若系统提示文件损坏或含有恶意软件，请停止运行。

## 上桌体验

- 背景保持静止。悬停可放大公共牌或查看各面额的筹码数量。骷髅和出局名次可帮助区分淘汰与本手弃牌。
- 拖动滑块靠近大盲倍数时会自动吸附，也可输入精确金额。全下仍需确认。
- 可随时保存比赛，收藏关键牌局逐步复盘，并在玩家档案里按起手牌查看胜率。
- Windows 和两种 Mac 都有独立安装包。原有存档、个人统计和对局规则保持兼容。

## 保存、退出与升级

点击「保存游戏」，看到保存成功后，在启动窗口按 `Ctrl+C` 停止游戏。仅关闭浏览器时，游戏服务仍会运行。同一台电脑同时只运行一份游戏，切换版本请先退出旧版。

存档和个人档案位于启动文件旁的 `data` 文件夹。升级时先停止旧版，备份整个 `data` 文件夹，再把副本放到新版启动文件旁。请保留原始备份，不要公开这个文件夹。

只有选用 AI 对手才需要配置模型服务，可能产生费用。Windows 密钥与当前用户绑定，macOS 密钥仅在本次运行中保留。

## 校验与源码

下载 [SHA-256 校验清单](https://github.com/ALLezSung/RiverClub/releases/download/v0.2.1/River-Club-v0.2.1-SHA256.txt)，在下载目录打开终端，运行对应命令，将结果与清单中同名文件的整行哈希值核对。

- Windows PowerShell　`Get-FileHash -Algorithm SHA256 .\River-Club-v0.2.1-Windows-x64.zip`
- macOS 终端　`shasum -a 256 River-Club-v0.2.1-macOS-*.zip`

开发者优先下载[经过独立构建验证的源码包](https://github.com/ALLezSung/RiverClub/releases/download/v0.2.1/River-Club-v0.2.1-source.zip)，按 [README](https://github.com/ALLezSung/RiverClub/blob/v0.2.1/README.md) 安装依赖。GitHub 自动生成的 Source code 归档同样提供源码。原始音频母带仅保留在 Git 仓库中。
