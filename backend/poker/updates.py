"""On-demand checks of the public River Club release, independent of game data."""

import asyncio
import platform
import re
import sys
import time

import httpx

REPOSITORY = "ALLezSung/RiverClub"
LATEST = f"https://api.github.com/repos/{REPOSITORY}/releases/latest"
RELEASES = f"https://github.com/{REPOSITORY}/releases"


def player_target():
    machine = platform.machine().lower()
    if sys.platform == "win32" and machine in ("amd64", "x86_64"):
        return "Windows-x64"
    if sys.platform == "darwin":
        return {"arm64": "macOS-arm64", "x86_64": "macOS-x64"}.get(machine)
    return None


def release_info(current, data, target):
    if (
        not isinstance(data, dict)
        or data.get("draft") is not False
        or data.get("prerelease") is not False
    ):
        raise ValueError("不是正式版本")
    tag = data.get("tag_name")
    if not isinstance(tag, str) or not re.fullmatch(
        r"v(?:0|[1-9][0-9]{0,8})(?:\.(?:0|[1-9][0-9]{0,8})){2}", tag
    ):
        raise ValueError("无法识别版本号")
    latest = tag[1:]
    newer = tuple(map(int, latest.split("."))) > tuple(map(int, current.split(".")))
    download = None
    if newer:
        # Never forward a remote URL, release notes or an arbitrary filename.
        download = f"{RELEASES}/tag/{tag}"
        name = f"River-Club-{tag}-{target}.zip"
        expected = f"{RELEASES}/download/{tag}/{name}"
        assets = data.get("assets")
        if (
            target
            and isinstance(assets, list)
            and any(
                isinstance(asset, dict)
                and asset.get("name") == name
                and asset.get("state") == "uploaded"
                and asset.get("browser_download_url") == expected
                for asset in assets
            )
        ):
            download = expected
    return dict(current=current, latest=latest, download=download)


class Updates:
    def __init__(self, current):
        self.current = current
        self.lock = asyncio.Lock()
        self.cached = None
        self.expires = 0

    async def check(self):
        async with self.lock:
            if self.cached and time.monotonic() < self.expires:
                return self.cached
            async with (
                asyncio.timeout(6),
                httpx.AsyncClient(timeout=5, trust_env=False) as client,
            ):
                response = await client.get(
                    LATEST,
                    headers={
                        "Accept": "application/vnd.github+json",
                        "User-Agent": "River-Club",
                    },
                )
                response.raise_for_status()
                self.cached = release_info(
                    self.current, response.json(), player_target()
                )
            self.expires = time.monotonic() + 300
            return self.cached
