"""Synchronize mechanical version fields and verify the current publication."""

import argparse
import json
from pathlib import Path

from scripts.release_files import ROOT, TARGETS, read_version, required, version

REPOSITORY = "ALLezSung/RiverClub"
SCREENSHOT = "docs/screenshots/river-1920.png"


def sync(root: Path = ROOT):
    """Leave third-party versions, release notes and all historical records alone."""
    current = read_version(root)
    for name in ("package.json", "package-lock.json"):
        path = required(root, "frontend/" + name)
        package = json.loads(path.read_text(encoding="utf8"))
        package["version"] = current
        if name == "package-lock.json":
            package["packages"][""]["version"] = current
        path.write_text(
            json.dumps(package, indent=2, ensure_ascii=False) + "\n",
            encoding="utf8",
            newline="\n",
        )
    path = required(root, "docs/玩家说明.txt")
    _, body = path.read_text(encoding="utf8").split("\n", 1)
    path.write_text(
        f"River Club {current}  ·  霓虹德州\n" + body, encoding="utf8", newline="\n"
    )


def check(root: Path = ROOT):
    current = version(root)
    tag = "v" + current
    base = "https://github.com/" + REPOSITORY
    files = [f"River-Club-{tag}-{target}.zip" for target in (*TARGETS, "source")]
    files.append(f"River-Club-{tag}-SHA256.txt")

    def doc(key):
        return required(root, key).read_text(encoding="utf8")

    for key, title in (
        ("README.md", f"# River Club · 霓虹德州 {tag}"),
        ("docs/发行.md", f"# River Club {tag} 发行指南"),
        ("docs/玩家说明.txt", f"River Club {current}  ·  霓虹德州"),
        (f"docs/验收-{tag}.md", f"# River Club {tag} 发布验收"),
    ):
        if doc(key).splitlines()[0] != title:
            raise ValueError(f"Version mismatch in {key}")
    evidence = json.loads(doc(f"docs/measurements/checks-{tag}.json"))
    if evidence.get("version") != current:
        raise ValueError(f"Version mismatch in the {tag} acceptance results")
    if f"## {tag}\n" not in doc("CHANGELOG.md"):
        raise ValueError(f"Missing changelog for {tag}")
    for key in ("README.md", "docs/RELEASE.md"):
        text = doc(key)
        for name in files:
            url = f"{base}/releases/download/{tag}/{name}"
            if f"]({url})" not in text:
                raise ValueError(f"Missing download link in {key}: {name}")
    screenshot = f"https://raw.githubusercontent.com/{REPOSITORY}/{tag}/{SCREENSHOT}"
    if f"]({screenshot})" not in doc("docs/RELEASE.md"):
        raise ValueError(f"Missing release screenshot for {tag}")
    # The screenshot lives in Git only. Code archives link to the tagged image.
    return tag


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--sync", action="store_true", help="update npm and player metadata first"
    )
    if parser.parse_args().sync:
        sync()
    print("River Club", check(), "version, release notes and download links OK")
