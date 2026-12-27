"""Loopback-only transport. The web client is always seat zero."""

import asyncio
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .agents import model
from .engine import InvalidAction
from .engine.settings import checked_settings
from .session import Session

ROOT = Path(__file__).resolve().parents[2]


class Profile(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    url: str = Field(min_length=1, max_length=1024)
    key: str = Field(default="", max_length=8192)
    model: str = Field(min_length=1, max_length=200)


def local_request(req):
    host = req.headers.get("host", "")
    origin = req.headers.get("origin")
    return host.split(":")[0] in ("127.0.0.1", "localhost") and (
        not origin or origin == "http://" + host
    )


def create_app(session: Session):
    db = session.store
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def protect(req: Request, call_next):
        if not local_request(req) or (
            req.method == "POST"
            and req.headers.get("content-type", "").partition(";")[0].strip().lower()
            != "application/json"
        ):
            return JSONResponse({"detail": "只允许本机同源访问"}, 403)
        return await call_next(req)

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
        config = checked_settings(raw)
        ids = {"ai:" + p["id"] for p in db.profiles()}
        if any(m.startswith("ai:") and m not in ids for m in config["bots"]):
            raise ValueError("请为 AI 选择模型")
        return config

    @app.get("/api/health")
    async def health():
        return {"name": "river-club"}

    @app.get("/api/menu")
    async def menu():
        return dict(
            settings=db.settings(),
            profiles=db.profiles(),
            saves=db.saves(),
            state=session.state(),
        )

    @app.post("/api/settings")
    async def settings(data: dict):
        return db.settings(checked(data))

    @app.post("/api/profiles")
    async def profile(config: Profile, test: bool = False):
        u = urlsplit(config.url)
        if (
            not u.hostname
            or u.username
            or u.password
            or u.query
            or u.fragment
            or not (
                u.scheme == "https"
                or u.scheme == "http"
                and u.hostname in ("127.0.0.1", "localhost", "::1")
            )
        ):
            raise ValueError("Base URL 请使用 HTTPS 或本机 HTTP，且不含凭据、查询参数")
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
        if not isinstance(data.get("version"), str) or (
            data.get("op") == "load" and not isinstance(data.get("id"), str)
        ):
            raise ValueError("请求格式无效")
        if data["op"] == "new":
            data["settings"] = checked(data["settings"])
        if data["op"] == "save":
            await session.save(data["version"])
        else:
            session.command(data)
        return session.state()

    @app.websocket("/api/live")
    async def ws(socket: WebSocket):
        if not local_request(socket):
            await socket.close(code=1008)
            return
        await socket.accept()

        async def send(q):
            while True:
                await socket.send_json(await q.get())

        with session.subscribe() as queue:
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
