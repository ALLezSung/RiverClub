"""Isolated Edge harness. No user data, models or public network required."""

import socket
from contextlib import contextmanager
from pathlib import Path
from threading import Thread
from time import sleep

import uvicorn
from playwright.sync_api import sync_playwright

from backend.poker.api import SERVER_LOOP, create_app
from backend.poker.session import Session
from backend.poker.storage import Store

from .workspace import temporary_directory


def start_game(page):
    page.get_by_role("button", name="新游戏", exact=True).click()
    page.get_by_role("button", name="开始游戏", exact=True).click()


@contextmanager
def browser_game(factory=Session, *args, **kwargs):
    with temporary_directory() as temp, socket.socket() as listener:
        session = factory(Store(Path(temp) / "test.db"), *args, **kwargs)
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        url = "http://127.0.0.1:" + str(listener.getsockname()[1])
        server = uvicorn.Server(
            uvicorn.Config(create_app(session), log_level="warning", loop=SERVER_LOOP)
        )
        thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            for _ in range(100):
                if server.started:
                    break
                sleep(0.06)
            assert server.started
            with sync_playwright() as p:
                browser = p.chromium.launch(
                    channel="msedge",
                    headless=True,
                    args=[
                        "--enable-unsafe-swiftshader",
                        "--autoplay-policy=user-gesture-required",
                    ],
                )
                try:
                    yield session, browser, url
                finally:
                    # Close live WebSockets before terminating the Edge process.
                    # Abrupt browser termination races Windows TCP shutdown.
                    try:
                        for context in browser.contexts:
                            for page in context.pages:
                                if not page.is_closed():
                                    page.close()
                        for _ in range(40):
                            if not session.clients:
                                break
                            sleep(0.025)
                    finally:
                        browser.close()
        finally:
            server.should_exit = True
            thread.join(6)
