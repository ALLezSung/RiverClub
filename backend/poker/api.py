"""Loopback-only transport. The web client is always seat zero."""

import asyncio
import sqlite3
import sys
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit

import httpx
from fastapi import FastAPI, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, field_validator

from .agents import model
from .analysis.schema import DamagedCareer
from .engine import InvalidAction
from .engine.settings import checked_settings, initial_settings
from .library import library
from .session import AccountingError, Session
from .storage import SettingsConflict, settings_version
from .storage.journal import FavoriteConflict
from .storage.saves import SaveConflict
from .updates import Updates

ROOT = Path(__file__).resolve().parents[2]
APP_VERSION = (ROOT / "VERSION").read_text(encoding="ascii").strip()
# Local browser sockets only. On Windows use the same event loop as the
# reload server to avoid Proactor shutdown races on abrupt tab disconnect.
SERVER_LOOP = "asyncio:SelectorEventLoop" if sys.platform == "win32" else "auto"


Volume = Annotated[int, Field(ge=0, le=100)]


class SaveEdit(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    revision: int = Field(ge=0)


class RenameSave(SaveEdit):
    title: str


class Effects(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    autosave: bool = True
    save_interval: int = Field(default=1, ge=1, le=100)
    ink: Literal["classic", "four"] = "classic"
    speed: Literal[0.5, 1, 1.5, 2] = 1
    decor: bool = True
    shake: bool = True
    crt: bool = False
    muted: bool = False
    master: Volume = 70
    music: Volume = 48
    game: Volume = 76
    ui: Volume = 55

    @field_validator("speed", mode="before")
    @classmethod
    def numeric_speed(cls, value):
        # Literal[1] would otherwise accept True since bool subclasses int.
        if type(value) not in (int, float):
            raise ValueError("动画速度必须为数字")
        return value


class Profile(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    url: str = Field(min_length=1, max_length=1024)
    key: str = Field(default="", max_length=8192)
    model: str = Field(min_length=1, max_length=200)

    @field_validator("model", "name", "url")
    @classmethod
    def trim_text(cls, field):
        if not field.strip():
            raise ValueError("配置项不能为空")
        return field.strip()

    @field_validator("url")
    @classmethod
    def valid_url(cls, value):
        # urlsplit alone accepts invalid port numbers. Check before persisting
        # a profile that would fail the transport on every subsequent hand.
        u = urlsplit(value)
        if (
            not u.hostname
            or u.port == 0
            or u.username is not None
            or u.password is not None
            or u.query
            or u.fragment
            or "\\" in value
            or any(c.isspace() or ord(c) < 32 for c in value)
            or not (
                u.scheme == "https"
                or u.scheme == "http"
                and u.hostname in ("127.0.0.1", "localhost", "::1")
            )
        ):
            raise ValueError("无效的模型地址")
        return value


def local_request(req):
    host = req.headers.get("host", "")
    origin = req.headers.get("origin")
    return host.split(":")[0] in ("127.0.0.1", "localhost") and (
        not origin or origin == "http://" + host
    )


def create_app(session: Session):
    db = session.store
    try:
        prefs = Effects.model_validate(db.effects())
    except (TypeError, ValueError, RecursionError):
        # A broken sound or display preference cannot block the save library.
        prefs = Effects()

    def apply_preferences():
        session.speed = prefs.speed
        session.autosave = prefs.autosave
        session.save_interval = prefs.save_interval

    apply_preferences()
    effects_revision = 0

    def effect_frame():
        return dict(
            effects=prefs.model_dump(),
            effects_revision=effects_revision,
            instance=session.instance,
        )

    app = FastAPI(version=APP_VERSION, docs_url=None, redoc_url=None, openapi_url=None)
    app.include_router(library(session))
    updates = Updates(APP_VERSION)

    @app.middleware("http")
    async def protect(req: Request, call_next):
        if not local_request(req) or (
            req.method == "POST"
            and req.headers.get("content-type", "").partition(";")[0].strip().lower()
            != "application/json"
        ):
            return JSONResponse({"detail": "只允许本机同源访问"}, 403)
        return await call_next(req)

    @app.exception_handler(DamagedCareer)
    async def damaged_career(req, exc):
        return JSONResponse({"detail": str(exc), "code": "damaged_career"}, 409)

    @app.exception_handler(AccountingError)
    async def accounting_error(req, exc):
        return JSONResponse({"detail": str(exc)}, 503)

    @app.exception_handler(sqlite3.Error)
    async def storage_error(req, exc):
        return JSONResponse({"detail": "暂时无法读写本地数据，请重试"}, 503)

    @app.exception_handler(SaveConflict)
    async def stale_save(req, exc):
        return JSONResponse({"detail": str(exc), "code": "save_conflict"}, 409)

    @app.exception_handler(SettingsConflict)
    async def stale_settings(req, exc):
        return JSONResponse({"detail": str(exc)}, 409)

    @app.exception_handler(FavoriteConflict)
    async def stale_favorite(req, exc):
        return JSONResponse({"detail": str(exc), "code": "favorite_conflict"}, 409)

    @app.exception_handler(ValueError)
    @app.exception_handler(RequestValidationError)
    @app.exception_handler(KeyError)
    async def errors(req, exc):
        msg = (
            str(exc)
            if type(exc) in (ValueError, InvalidAction)
            else "请检查设置与输入范围"
        )
        return JSONResponse({"detail": msg}, 400)

    def checked(raw):
        config = checked_settings(raw, preferences=True)
        ids = {"ai:" + p["id"] for p in db.profiles()}
        if any(m.startswith("ai:") and m not in ids for m in config["bots"]):
            raise ValueError("请为 AI 选择模型")
        return config

    @app.get("/api/health")
    async def health():
        return {
            "name": "river-club",
            "version": app.version,
            "policy": session.policy.version,
        }

    @app.post("/api/updates")
    async def check_updates():
        if session.game is not None:
            raise ValueError("请回到主菜单后检查更新")
        try:
            return await updates.check()
        except (httpx.HTTPError, OSError, TimeoutError, ValueError, RecursionError):
            return JSONResponse({"detail": "暂时无法检查更新，请稍后重试"}, 503)

    @app.get("/api/saves")
    async def saves():
        # An out-of-interval save (including the very first one) can reveal
        # an elimination even if its rank is redacted during an all-in.
        return [] if session.feed.reveal is not None else db.saves()

    def check_save_menu():
        if session.game is not None:
            raise SaveConflict("当前牌局已开始，请回到主菜单后管理存档")

    @app.get("/api/saves/{key}/result")
    async def result(key: str, revision: Annotated[int, Query(ge=0)]):
        check_save_menu()
        return db.slots.result(key, revision)

    @app.post("/api/saves/{key}/rename")
    async def rename_save(key: str, data: RenameSave):
        check_save_menu()
        return db.slots.rename(key, data.revision, data.title)

    @app.post("/api/saves/{key}/delete")
    async def delete_save(key: str, data: SaveEdit):
        check_save_menu()
        db.slots.delete(key, data.revision)
        return dict(ok=True)

    @app.get("/api/menu")
    async def menu():
        return dict(
            settings=db.settings() if not session.game else None,
            profiles=db.profiles() if not session.game else [],
            saves=await saves(),
            **effect_frame(),
            state=session.state(),
        )

    @app.post("/api/effects")
    async def effects(
        values: Effects, snapshot: bool = False, instance: str | None = None
    ):
        nonlocal prefs, effects_revision
        if instance is not None and instance != session.instance:
            return JSONResponse({"detail": "服务已重启，请重新设置"}, 409)
        # A slider or switch updates only its own fields. No await between
        # merging, persisting and publishing the corresponding revision.
        merged = prefs.model_copy(update=values.model_dump(exclude_unset=True))
        if merged != prefs:
            db.effects(merged.model_dump())
            prefs = merged
            apply_preferences()
            effects_revision += 1
            session.broadcast(effect_frame())
        return effect_frame() if snapshot else prefs

    @app.get("/api/seats/{index}")
    async def seat(
        index: int, epoch: str, hidden: bool = False, revision: int | None = None
    ):
        # A delayed pre-showdown request must never be upgraded to a reply
        # with the final chip balance, win rate or net result.
        if revision is not None and revision != session.revision:
            return JSONResponse({"detail": "席位数据已更新"}, 409)
        return session.seat_info(index, epoch, hidden)

    @app.get("/api/settings")
    async def current_settings():
        current = db.settings()
        return dict(
            settings=current,
            profiles=db.profiles(),
            settings_version=settings_version(current),
        )

    @app.post("/api/settings")
    async def settings(data: dict, expected: str | None = None):
        return db.settings(checked(data), expected=expected)

    @app.post("/api/profiles")
    async def profile(config: Profile, test: bool = False):
        if test:
            try:
                async with asyncio.timeout(12):
                    choice = await model.request(
                        config.model_dump(),
                        dict(
                            actor=0,
                            legal=dict(
                                check=True,
                                fold=False,
                                allin=False,
                                minimum=None,
                                call=0,
                            ),
                            test="Connectivity test. Return check.",
                        ),
                    )
                    if choice != ("check", 0):
                        raise ValueError()
            except Exception:
                raise ValueError("测试失败，请检查地址、模型、密钥或 JSON 响应")
            return dict(ok=True)
        return dict(id=db.set_profile(**config.model_dump()))

    @app.post("/api/play")
    async def play(data: dict):
        if not isinstance(data.get("version"), str):
            raise ValueError("请求格式无效")
        if data.get("op") == "load" and (
            not isinstance(data.get("id"), str)
            or (
                "revision" in data
                and (type(data["revision"]) is not int or data["revision"] < 0)
            )
        ):
            raise ValueError("请求格式无效")
        if data["op"] == "new":
            # A second window may have changed a model or the table size
            # since the last menu load. Keep explicit settings for old clients.
            if "settings_version" in data and (
                not isinstance(data["settings_version"], str) or "settings" not in data
            ):
                raise ValueError("请求格式无效")
            if "settings" not in data:
                data["settings"] = db.settings() or initial_settings()
            data["settings"] = checked(data["settings"])
        version = session.version
        if data["op"] == "save":
            await session.save(data["version"])
        else:
            session.command(data)
        return session.response() if version != session.version else session.state()

    @app.websocket("/api/live")
    async def ws(socket: WebSocket):
        if not local_request(socket):
            await socket.close(code=1008)
            return
        await socket.accept()

        async def send(q):
            while True:
                message = await q.get()
                try:
                    await socket.send_json(message)
                finally:
                    q.task_done()

        with session.subscribe() as queue:
            queue.put_nowait(effect_frame())
            task = asyncio.create_task(send(queue))
            try:
                while True:
                    await socket.receive_text()
            except WebSocketDisconnect:
                pass
            finally:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    if (ROOT / "frontend/dist").exists():
        app.mount("/", StaticFiles(directory=ROOT / "frontend/dist", html=True))
    return app
