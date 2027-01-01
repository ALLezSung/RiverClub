"""Exercise a native Windows or macOS release, including a restart, with disposable data.

Run from a development environment, pointing at a trusted extracted release.
This refuses to start if the normal game port is occupied.
"""

import argparse
import errno
import json
import os
import socket
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.request import ProxyHandler, build_opener

from playwright.sync_api import sync_playwright

from scripts.package_release import VERSION

from .presentation_qa import MONITOR, check_audio
from .sync_qa import click, exit_game, menu
from .workspace import temporary_directory

ADDRESS = ("127.0.0.1", 8765)
URL = "http://%s:%d" % ADDRESS
HEALTH = {"name": "river-club", "version": VERSION, "policy": "river-mccfr-v2"}


def check_available():
    # Match the listener used by asyncio. On POSIX create_server permits
    # closed connections in TIME_WAIT, never sharing a live listening port.
    # On Windows it deliberately leaves SO_REUSEADDR off.
    with socket.create_server(ADDRESS, reuse_port=False):
        pass


def wait_until_stopped():
    # A Windows venv launcher can exit slightly before its worker releases the
    # listener. Poll only after terminating our own test process. Never reuse
    # another game's listener or send a request to an unexpected instance.
    deadline = time.monotonic() + 3
    while True:
        try:
            check_available()
            return
        except OSError as exc:
            if exc.errno != errno.EADDRINUSE or time.monotonic() >= deadline:
                raise
            time.sleep(0.025)


@contextmanager
def server(root, data):
    check_available()
    env = {
        k: v
        for k, v in os.environ.items()
        if k
        in {
            "SYSTEMROOT",
            "SYSTEMDRIVE",
            "COMSPEC",
            "TEMP",
            "TMP",
            "TMPDIR",
            "USERPROFILE",
            "LOCALAPPDATA",
            "APPDATA",
            "HOME",
            "LANG",
            "LC_ALL",
            "WINDIR",
        }
    }
    if data is not None:
        env["RIVER_DATA"] = str(data)
    env["NO_PROXY"] = "*"
    win = os.name == "nt"
    flags = subprocess.CREATE_NO_WINDOW if win else 0
    if win:
        env["PATH"] = str(Path(env["SYSTEMROOT"]) / "System32")
        probe_cmd = [env["COMSPEC"], "/d", "/c", "Start.bat", "--no-browser"]
        if (root / "game/runtime/python.exe").is_file():
            cmd = ["game/runtime/python.exe", "-I", "-B", "game/launch.py"]
        else:
            cmd = [".venv/Scripts/python.exe", "-B", "scripts/launch.py"]
        start = [str(root / cmd[0]), *cmd[1:], "--no-browser"]
    else:
        env["PATH"] = "/usr/bin:/bin"
        start = probe_cmd = [str(root / "Start.command"), "--no-browser"]
    process = subprocess.Popen(start, cwd=root, env=env, creationflags=flags)
    try:
        opener = build_opener(ProxyHandler({}))
        # A cold hosted runner may need extra time to load native extensions.
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise RuntimeError(f"release exited with {process.returncode}")
            try:
                with opener.open(URL + "/api/health", timeout=0.5) as response:
                    assert json.load(response) == HEALTH
                break
            except OSError:
                time.sleep(0.1)
        else:
            raise TimeoutError("backend did not start")
        # A second start must find the same instance instead of replacing it.
        probe = subprocess.run(
            probe_cmd,
            cwd=root,
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=30,
            creationflags=flags,
        )
        assert probe.returncode == 0 and b"already running" in probe.stdout, (
            probe.stdout,
            probe.stderr,
        )
        yield
    finally:
        if process.poll() is None:
            process.terminate()
        process.wait(timeout=10)
        wait_until_stopped()


def finish_hand(page):
    # Keep playing after the restart. The live server chooses the deal.
    for _ in range(40):
        ready = page.locator(
            ".bar .mint:enabled,.bar .all:enabled,.bar .result,.end .wide,.bar .star"
        ).first
        ready.wait_for()
        if page.locator(".bar .result,.end .wide,.bar .star").count():
            return
        if page.locator(".bar .mint:enabled").count():
            page.locator(".bar .mint:enabled").click()
        else:
            page.locator(".bar .all:enabled").click()
            page.get_by_role("button", name="确认全下").click()
        page.wait_for_timeout(120)
    raise AssertionError("Unfinished hand after restart")


def save(page):
    click(page, "保存游戏")
    page.get_by_text("已保存当前牌局").wait_for()
    (row,) = page.request.get(URL + "/api/saves").json()
    return row


def check_overwrite(page, original):
    finish_hand(page)
    game = page.request.get(URL + "/api/menu").json()["state"]["game"]
    assert game["done"]
    if game["over"]:
        click(page, "关闭排名")
    click(page, "收藏本手")
    page.get_by_role("button", name="已收藏").wait_for()
    updated = save(page)
    assert updated["id"] == original["id"] and updated["stamp"] > original["stamp"]
    assert updated["custom"] and updated["title"] == "重启测试"
    exit_game(page)
    menu(page)
    stats = page.request.get(URL + "/api/career").json()
    history = page.request.get(URL + "/api/history").json()
    assert stats["totals"]["hands"] == len(history["items"]) == 1
    click(page, "加载存档")
    click(page, "删除")
    assert updated["title"] in page.get_by_role("alertdialog").inner_text()
    click(page, "确认删除")
    page.get_by_text("暂无存档").wait_for()
    assert page.request.get(URL + "/api/saves").json() == []
    assert page.request.get(URL + "/api/career").json() == stats
    assert page.request.get(URL + "/api/history").json() == history
    key = history["items"][0]["id"]
    assert page.request.get(URL + "/api/review/" + key).json()["steps"] > 1


def run(root, *, fresh=False, chromium=False):
    if fresh and (root / "data").exists():
        raise ValueError("Expected a fresh extraction, never use an existing database")
    errors = []
    externals = []
    resources = set()
    original = None
    with temporary_directory() as data, sync_playwright() as p:
        browser = p.chromium.launch(
            channel=None if chromium else "msedge", headless=True
        )
        try:
            for boot in (1, 2):
                with server(root, None if fresh else data):
                    if fresh:
                        assert (root / "data/river.db").is_file() and not (
                            root / "game/data"
                        ).exists()
                    page = browser.new_page(viewport=dict(width=1366, height=768))
                    page.set_default_timeout(20000)
                    page.add_init_script("(" + MONITOR + ")()")

                    def local(route):
                        request = route.request
                        if request.url.startswith(URL + "/"):
                            resources.add(request.url[len(URL) :])
                            route.continue_()
                        else:
                            externals.append(request.url)
                            route.abort()

                    page.route("**/*", local)
                    page.on("pageerror", lambda error: errors.append(str(error)))
                    page.on(
                        "websocket",
                        lambda ws: (
                            externals.append(ws.url)
                            if not ws.url.startswith(URL.replace("http:", "ws:") + "/")
                            else None
                        ),
                    )
                    page.on(
                        "response",
                        lambda r: (
                            errors.append((r.status, r.url))
                            if r.status >= 400
                            else None
                        ),
                    )

                    if boot == 1:
                        assert page.request.get(URL + "/api/saves").json() == []
                        # Exercise Windows secret storage on the portable Python.
                        # No network probe or AI player is selected.
                        profile = page.request.post(
                            URL + "/api/profiles",
                            data=dict(
                                name="Offline QA",
                                url="http://127.0.0.1:1/v1",
                                model="qa",
                                key="portable-test-value",
                            ),
                        )
                        assert profile.ok
                        profile_id = profile.json()["id"]
                        assert page.request.post(
                            URL + "/api/settings",
                            data=dict(
                                small=100,
                                stack=20000,
                                bots=["normal"],
                                styles=["station"],
                                interval=20,
                            ),
                        ).ok
                        assert page.request.post(
                            URL + "/api/effects", data={"ink": "four", "speed": 2}
                        ).ok
                    else:
                        saved = page.request.get(URL + "/api/menu").json()["profiles"]
                        assert saved == [
                            dict(
                                id=profile_id,
                                name="Offline QA",
                                url="http://127.0.0.1:1/v1",
                                model="qa",
                            )
                        ]
                        # Exercise the 2D fallback as well as the regular production renderer.
                        page.add_init_script("""(()=>{
                        Object.defineProperty(navigator,'gpu',{get:()=>undefined});
                        const get=HTMLCanvasElement.prototype.getContext
                        HTMLCanvasElement.prototype.getContext=function(type,...args){
                        return /webgl/.test(type)?null:get.call(this,type,...args)}
                        })()""")
                    page.goto(URL)
                    menu(page)
                    assert page.locator("footer span").inner_text() == f"V {VERSION}"
                    assert page.locator("footer button").inner_text() == "检查更新"
                    check_audio(page)
                    if boot == 1:
                        click(page, "新游戏")
                        assert page.get_by_label("参与人数").input_value() == "2"
                        assert (
                            page.get_by_label("电脑 1 风格").input_value() == "station"
                        )
                        click(page, "开始游戏")
                    else:
                        assert original is not None
                        assert page.request.get(URL + "/api/saves").json() == [original]
                        click(page, "加载存档")
                        click(page, "重命名")
                        page.get_by_role("textbox", name="存档名称").fill("重启测试")
                        click(page, "确认重命名")
                        page.get_by_text("重启测试", exact=True).wait_for()
                        click(page, "载入")
                    page.locator(".scene canvas").wait_for()
                    assert page.locator(".seat").count() == 2
                    page.locator(".hole img").first.wait_for()
                    page.locator(".rail:empty").wait_for()
                    current = page.request.get(URL + "/api/menu").json()
                    assert current["effects"]["ink"] == "four"
                    game = current["state"]["game"]
                    page.wait_for_function("audioLog.loops.length >= 2")
                    if boot == 1:
                        original = save(page)
                        hole = game["seats"][0]["hole"]
                    else:
                        assert game["seats"][0]["hole"] == hole
                        assert page.locator(".scene canvas").evaluate(
                            "c=>Boolean(c.getContext('2d'))"
                        )
                        check_overwrite(page, original)
                        # This random match may never reach the rankings. Keep
                        # checking the packaged track without preloading it in play.
                        duration = page.evaluate("""async () => {
                            const r = await fetch('/audio/podium.wav');
                            const context = new OfflineAudioContext(2, 1, 24000);
                            const music = await context.decodeAudioData(await r.arrayBuffer());
                            return Math.round(music.duration * 10);
                        }""")
                        assert duration == 288
                    page.wait_for_timeout(400)
                    page.close()
                    print(f"Offline boot {boot}: {VERSION} verified", flush=True)
        finally:
            browser.close()
    assert not errors, (errors, externals)
    assert not externals, externals
    assert all(
        "/audio/" + name in resources
        for name in ["neon.wav", "velvet.wav", "podium.wav", "foley.wav", "clips.json"]
    )
    print(
        "Restart, audio, profile, settings, save, rename, reload, overwrite, deletion, "
        "statistics, replay and Canvas fallback OK.",
        len(resources),
        "local resources. External page requests:",
        len(externals),
    )


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("root", type=Path)
    args.add_argument("--chromium", action="store_true")
    options = args.parse_args()
    run(options.root.resolve(), chromium=options.chromium)
