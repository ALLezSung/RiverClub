"""Offline release inventory. Run in the development environment with --check to verify."""

import argparse
import json
import re
import subprocess
from dataclasses import dataclass
from importlib.metadata import distribution
from pathlib import Path

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

ROOT = Path(__file__).resolve().parents[1]
FRONT = ROOT / "frontend"
LICENSES = ROOT / "licenses"
TARGET = LICENSES / "third-party"
NOTICE = re.compile(
    r"(?:licen[cs]e|notice|copying|copyright)(?:[.-].+)?", re.IGNORECASE
)

# Only emitted modules and assets matter. The install tree also contains
# tests, type declarations, optional decoders and the compiler toolchain.
BUNDLED = r"""
import { build } from "vite";
const result = await build({
  configLoader: "runner",
  publicDir: false,
  logLevel: "silent",
  build: { write: false, emptyOutDir: false }
});
const packages = new Set();
function add(id) {
  if (id.startsWith("\0vite/")) packages.add("node_modules/vite");
  const path = id.replaceAll("\\", "/");
  const first = path.indexOf("node_modules/");
  const last = path.lastIndexOf("node_modules/");
  if (first < 0) return;
  const pkg = path.slice(last).match(/^node_modules\/(?:@[^/]+\/)?[^/?]+/);
  if (pkg) packages.add(path.slice(first, last) + pkg[0]);
}
for (const {output} of [result].flat()) {
  for (const item of output) {
    if (item.type === "chunk") {
      for (const [id, module] of Object.entries(item.modules))
        if (module.renderedLength > 0 || id.endsWith(".css")) add(id);
    } else {
      for (const file of item.originalFileNames) add(file);
    }
  }
}
process.stdout.write(JSON.stringify([...packages].sort()));
"""


@dataclass(frozen=True)
class Package:
    name: str
    version: str
    license: str
    files: tuple[Path, ...]


def python_packages():
    """Resolve only the active Requires-Dist edges of the pinned runtime roots."""
    entries = (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()
    todo = [
        Requirement(line)
        for line in entries
        if line.strip() and not line.startswith("#")
    ]
    found = {}
    while todo:
        req = todo.pop()
        if req.marker and not req.marker.evaluate({"extra": ""}):
            continue
        if req.extras:
            raise ValueError(f"请先核实新增的可选依赖 {req}")
        key = canonicalize_name(req.name)
        dist = distribution(req.name)
        if not req.specifier.contains(dist.version, prereleases=True):
            raise ValueError(f"安装的 {dist.name} {dist.version} 不符合 {req}")
        if key in found:
            continue
        meta = dist.metadata
        files = tuple(
            sorted(
                dist.locate_file(f)
                for f in dist.files or ()
                if NOTICE.fullmatch(f.name) and ".dist-info" in f.parts[0]
            )
        )
        found[key] = Package(
            dist.name,
            dist.version,
            meta.get("License-Expression") or meta.get("License") or "—",
            files,
        )
        todo.extend(Requirement(dep) for dep in dist.requires or [])
    return sorted(found.values(), key=lambda p: p.name.lower())


def browser_packages():
    """Inspect Vite's production output in memory, leaving the release build untouched."""
    lock = json.loads((FRONT / "package-lock.json").read_text(encoding="utf-8"))
    paths = json.loads(
        subprocess.check_output(
            ["node", "--input-type=module", "-e", BUNDLED], cwd=FRONT
        )
    )
    for relative in paths:
        directory = FRONT / relative
        meta = json.loads((directory / "package.json").read_text(encoding="utf-8"))
        if meta["name"] != relative.rsplit("node_modules/", 1)[-1]:
            raise ValueError(f"包名与安装位置不匹配 {relative}")
        if lock["packages"][relative]["version"] != meta["version"]:
            raise ValueError(f"{relative} 与 package-lock.json 版本不一致")
        files = tuple(
            sorted(
                f
                for f in directory.iterdir()
                if f.is_file() and NOTICE.fullmatch(f.name)
            )
        )
        yield Package(meta["name"], meta["version"], meta.get("license", "—"), files)


def archive(pkg, category, old, files):
    """Reuse original files byte for byte and keep every distinct release notice."""
    if not pkg.files:
        raise ValueError(f"{pkg.name} 未找到包内许可，需人工核查")
    links = []
    preferred = LICENSES / (pkg.name.replace("/", "-") + ".txt")
    for path in pkg.files:
        raw = path.read_bytes()
        if not raw:
            raise ValueError(f"{path} 内容为空")
        existing = next((p for p in [preferred, *old] if old.get(p) == raw), None)
        if existing:
            relative = "../" + existing.name
        else:
            relative = f"{category}/{pkg.name}/{path.name}"
            if files.setdefault(relative, raw) != raw:
                raise ValueError(f"同名不同内容，需分版本归档 {relative}")
        links.append(f"[{path.name}]({relative})")
    return " · ".join(links)


def collect():
    old = {p: p.read_bytes() for p in sorted(LICENSES.glob("*.txt"))}
    files = {}
    lines = [
        "# River Club 第三方运行时许可",
        "",
        (
            "下表记录本机安装包声明的名称、版本与许可。原文按字节保留。"
            "已归档的六份前端许可仍在上级目录。同一份原文可以对应多个项目。"
        ),
        "",
        (
            "后端从 requirements.txt 出发，按本次 Python 环境生效的依赖条件递归查找。"
            "前端以 Vite 生产构建中有输出的代码、样式和字体为准，核对 package-lock.json 版本。"
            "Vite 一行对应注入网页的预加载辅助代码。其原始许可文件另含构建器自身的依赖说明，"
            "不代表其中所有软件均进入网页。"
        ),
    ]
    for title, category, packages in [
        ("后端 Python", "python", python_packages()),
        ("浏览器代码与字体", "npm", list(browser_packages())),
    ]:
        lines.extend(
            [
                "",
                f"## {title}（{len(packages)}）",
                "",
                "| 项目 | 版本 | 声明许可 | 原文 |",
                "| --- | --- | --- | --- |",
            ]
        )
        for pkg in packages:
            links = archive(pkg, category, old, files)
            lines.append(f"| {pkg.name} | {pkg.version} | {pkg.license} | {links} |")
    lines.extend(
        [
            "",
            "## 离线复核",
            "",
            (
                "使用已安装开发依赖（含 packaging）的项目 Python 环境，准备好 Node.js "
                "和 frontend/node_modules 后，在项目根目录运行以下命令。"
            ),
            "",
            "~~~powershell",
            "python scripts/collect_licenses.py --check",
            "~~~",
            "",
            (
                "去掉 --check 可重新生成本索引和新增许可副本。脚本仅在内存中构建前端，"
                "不请求外部资源，不更改游戏发布文件。升级依赖后请重新核对版本和原文。"
            ),
            "",
        ]
    )
    files["README.md"] = "\n".join(lines).encode("utf-8")
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="compare without writing")
    check = parser.parse_args().check
    expected = collect()
    if check:
        differences = [
            name
            for name, content in expected.items()
            if not (TARGET / name).is_file() or (TARGET / name).read_bytes() != content
        ]
        differences.extend(
            f.relative_to(TARGET).as_posix()
            for f in TARGET.rglob("*")
            if f.is_file()
            and NOTICE.fullmatch(f.name)
            and f.relative_to(TARGET).as_posix() not in expected
        )
        if differences:
            raise SystemExit("许可归档与本地安装不符\n" + "\n".join(differences))
    else:
        for name, content in expected.items():
            path = TARGET / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
    print("License inventory OK", len(expected) - 1, "additional files")


if __name__ == "__main__":
    main()
