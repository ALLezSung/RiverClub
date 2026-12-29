# 参与 River Club

你可以帮忙复现一手牌、改进说明、设计原创像素图，或提交代码和测试。第一次参与时，可以从一个能独立验证的小问题开始。

## 反馈问题或讨论功能

先在 [Issues](https://github.com/ALLezSung/RiverClub/issues) 搜索已有讨论。找到相同问题时，补充遗漏的条件或复现方法。没有合适的条目时，可以[新建 Issue](https://github.com/ALLezSung/RiverClub/issues/new)。

- **报告问题**　写明游戏版本、操作系统、浏览器、最短复现步骤，以及预期和实际结果。牌局问题请补充人数、盲注、筹码和行动顺序。
- **建议功能**　说清遇到的困难、发生场景和希望得到的结果。涉及规则、存档格式或大范围界面改动时，请先讨论方案。
- **保护隐私**　用合成牌局重现问题。请勿上传真实存档、数据库、密钥、模型请求或含个人路径的日志。截图也要检查。

## 获取源码并运行

准备 Git、Python、Node.js 和 npm。建议与 CI 一致，使用 CPython 3.14.10 和 Node.js 26.13.1。浏览器回归需要 Microsoft Edge。以下命令从克隆仓库开始。

```sh
git clone https://github.com/ALLezSung/RiverClub.git
cd RiverClub
git switch --no-track -c fix/short-description origin/main
```

请把 `fix/short-description` 换成描述改动的分支名。已有克隆可先用 `git fetch origin` 更新上游基线。使用[开发者源码包](https://github.com/ALLezSung/RiverClub/releases/latest)时，解压后进入含 `VERSION` 的目录即可，提交 PR 仍需 Git 仓库。

在仓库根目录创建并激活虚拟环境，选用与你的终端对应的一组命令。

**Windows PowerShell**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
$env:RIVER_DATA = "$PWD\.review\dev-data"
```

**macOS 或 Linux**

```sh
python3 -m venv .venv
. .venv/bin/activate
export RIVER_DATA="$PWD/.review/dev-data"
```

安装锁定的依赖并启动开发服务。

```sh
python -m pip install -r requirements-dev.txt -c requirements-runtime.lock
npm --prefix frontend ci --ignore-scripts
python -B -m scripts.launch --dev
```

浏览器会打开[开发牌桌](http://127.0.0.1:5173/)。Vite 提供热更新，后端监听 `127.0.0.1:8765`。调试时可查看[健康检查](http://127.0.0.1:8765/api/health)和网络面板中的 `/api/live`。Windows 也可运行 `scripts\dev.bat`。切换实例前先在启动终端按 `Ctrl+C` 停止服务。

## 修改与测试

先看[架构与兼容](架构与兼容.md)，一次集中解决一个问题。修复缺陷时加入可复现的测试。保留旧存档、统计与复盘的兼容性。策略只接收行动者能看到的信息，复盘不得写回统计。测试使用隔离数据。

新增或移动文件时，核对[源码清单](../scripts/release_files.json)与[归档范围](发行.md#文件归属)。使用原创素材，记录外部依赖与素材的来源和许可。提交前请确认有权按 [Apache-2.0](../LICENSE) 贡献代码。音频、母带、截图和商标的授权范围见[资源说明](资源.md)与[项目许可](../README.md#许可与资源)。

```sh
python -B scripts/check_project.py --plan
python -B scripts/check_project.py
```

第一条预览范围，第二条执行检查。只调试存档模块时可用 `python -B scripts/check_project.py --module saves`。提交前请按完整差异验证。更多命令、浏览器测试及结果位置见[测试指南](测试.md)。

## 提交 Pull Request

1. 在 GitHub [创建 Fork](https://github.com/ALLezSung/RiverClub/fork)。按上面的克隆方式，`origin` 指向上游仓库。用 `git remote add fork https://github.com/YOUR-NAME/RiverClub.git` 添加自己的 Fork，替换用户名。
2. 用 `git status` 和 `git diff --check` 查看改动。暂存相关文件并复查 `git diff --cached`。用 `git var GIT_AUTHOR_IDENT` 和 `git var GIT_COMMITTER_IDENT` 确认两者均使用 GitHub noreply 邮箱。
3. 提交后运行 `git push -u fork HEAD`，向 `ALLezSung/RiverClub` 的 `main` [发起 PR](https://github.com/ALLezSung/RiverClub/compare)。说明动机、行为变化、验证结果和兼容风险，关联已有 Issue。界面改动请附合成数据截图。
4. 查看检查结果，回应审阅意见，在同一分支追加修正提交。请保留公开提交历史和已有发行标签。
