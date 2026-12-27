# River Club 第三方运行时许可

下表记录本机安装包声明的名称、版本与许可。原文按字节保留。已归档的六份前端许可仍在上级目录。同一份原文可以对应多个项目。

后端从 requirements.txt 出发，按本次 Python 环境生效的依赖条件递归查找。前端以 Vite 生产构建中有输出的代码、样式和字体为准，核对 package-lock.json 版本。Vite 一行对应注入网页的预加载辅助代码。其原始许可文件另含构建器自身的依赖说明，不代表其中所有软件均进入网页。

## 后端 Python（19）

| 项目 | 版本 | 声明许可 | 原文 |
| --- | --- | --- | --- |
| annotated-doc | 0.0.7 | MIT | [LICENSE](python/annotated-doc/LICENSE) |
| annotated-types | 0.8.0 | MIT | [LICENSE](python/annotated-types/LICENSE) |
| anyio | 4.16.0 | MIT | [LICENSE](python/anyio/LICENSE) |
| certifi | 2026.11.20 | MPL-2.0 | [LICENSE](python/certifi/LICENSE) |
| click | 8.5.1 | BSD-3-Clause | [LICENSE.txt](python/click/LICENSE.txt) |
| fastapi | 0.168.5 | MIT | [LICENSE](python/fastapi/LICENSE) |
| h11 | 0.16.0 | MIT | [LICENSE.txt](python/h11/LICENSE.txt) |
| httpcore | 1.0.9 | BSD-3-Clause | [LICENSE.md](python/httpcore/LICENSE.md) |
| httpx | 0.29.0 | BSD-3-Clause | [LICENSE.md](python/httpx/LICENSE.md) |
| idna | 3.22 | BSD-3-Clause | [LICENSE.md](python/idna/LICENSE.md) |
| opentelemetry-api | 1.46.2 | Apache-2.0 | [LICENSE](python/opentelemetry-api/LICENSE) |
| pokerkit | 0.7.9 | MIT | [LICENSE](python/pokerkit/LICENSE) |
| pydantic | 2.14.4 | MIT | [LICENSE](python/pydantic/LICENSE) |
| pydantic_core | 2.50.5 | MIT | [LICENSE](python/pydantic_core/LICENSE) |
| starlette | 1.11.2 | BSD-3-Clause | [LICENSE.md](python/starlette/LICENSE.md) |
| typing-inspection | 0.4.5 | MIT | [LICENSE](python/typing-inspection/LICENSE) |
| typing_extensions | 4.16.0 | PSF-2.0 | [LICENSE](python/typing_extensions/LICENSE) |
| uvicorn | 0.58.0 | BSD-3-Clause | [LICENSE.md](python/uvicorn/LICENSE.md) |
| websockets | 17.4 | BSD-3-Clause | [LICENSE](python/websockets/LICENSE) |

## 浏览器代码与字体（13）

| 项目 | 版本 | 声明许可 | 原文 |
| --- | --- | --- | --- |
| @fontsource/press-start-2p | 5.3.1 | OFL-1.1 | [LICENSE](../@fontsource-press-start-2p.txt) |
| @fontsource/silkscreen | 5.3.1 | OFL-1.1 | [LICENSE](../@fontsource-silkscreen.txt) |
| colord | 2.14.1 | MIT | [LICENSE.md](npm/colord/LICENSE.md) |
| earcut | 3.3.0 | ISC | [LICENSE](npm/earcut/LICENSE) |
| eventemitter3 | 5.0.4 | MIT | [LICENSE](npm/eventemitter3/LICENSE) |
| ismobilejs | 1.1.1 | MIT | [LICENSE](npm/ismobilejs/LICENSE) |
| lucide-react | 0.511.0 | ISC | [LICENSE](../lucide-react.txt) |
| parse-svg-path | 0.2.0 | MIT | [LICENSE](npm/parse-svg-path/LICENSE) |
| pixi.js | 8.24.0 | MIT | [LICENSE](../pixi.js.txt) |
| react | 19.3.1 | MIT | [LICENSE](../react.txt) |
| react-dom | 19.3.1 | MIT | [LICENSE](../react-dom.txt) |
| scheduler | 0.28.0 | MIT | [LICENSE](../react-dom.txt) |
| vite | 7.3.8 | MIT | [LICENSE.md](npm/vite/LICENSE.md) |

## 离线复核

使用已安装开发依赖（含 packaging）的项目 Python 环境，准备好 Node.js 和 frontend/node_modules 后，在项目根目录运行以下命令。

~~~powershell
python scripts/collect_licenses.py --check
~~~

去掉 --check 可重新生成本索引和新增许可副本。脚本仅在内存中构建前端，不请求外部资源，不更改游戏发布文件。升级依赖后请重新核对版本和原文。
