"""Menu-only routes. A live runout cannot be inspected through the career counters."""

import asyncio
import json
from collections import OrderedDict

from fastapi import APIRouter, Response
from pydantic import BaseModel, ConfigDict, Field

from .analysis.career import report
from .analysis.export import export_csv
from .analysis.review import Replay


class NewName(BaseModel):
    title: str
    revision: str | None = None


class DeleteFavorite(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    revision: str = Field(min_length=1, max_length=32)


class Clear(BaseModel):
    confirm: str


def library(session):
    routes = APIRouter(prefix="/api")
    journal = session.store.journal
    # Per local server, bounded even when a window closes without notifying us.
    replays = OrderedDict()

    def ready():
        if session.game is not None:
            raise ValueError("请回到主菜单后打开玩家档案")

    @routes.get("/career")
    async def career():
        ready()
        return report(journal.stats())

    @routes.get("/career.csv")
    async def export():
        ready()
        return Response(
            export_csv(journal.stats()),
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="river-club.csv"'},
        )

    @routes.post("/career/clear")
    async def clear(data: Clear):
        ready()
        if data.confirm not in ("清空统计", "清空损坏统计"):
            raise ValueError("需要再次确认")
        journal.clear(damaged_only=data.confirm == "清空损坏统计")
        return report(journal.stats())

    @routes.get("/history")
    async def history(offset: int = 0):
        ready()
        if not 0 <= offset <= 2**31 - 1:
            raise ValueError("无效的分页")
        return journal.recent(offset)

    @routes.post("/history/{key}/rename")
    async def rename(key: str, data: NewName):
        ready()
        revision = journal.rename(key, data.title, data.revision)
        replays.pop(key, None)
        return dict(ok=True, revision=revision)

    @routes.post("/history/{key}/delete")
    async def delete(key: str, data: DeleteFavorite):
        ready()
        journal.delete(key, data.revision)
        replays.pop(key, None)
        return dict(ok=True)

    @routes.post("/review/{key}/close")
    async def close_review(key: str):
        replays.pop(key, None)
        return dict(ok=True)

    @routes.get("/review/{key}")
    async def frame(key: str, step: int = 0, omni: bool = False):
        ready()
        entry = replays.pop(key, None)
        source = journal.replay_source(key)
        if entry is None or entry[0] != source:
            entry = source, Replay(json.loads(source))
        replays[key] = entry
        if len(replays) > 4:
            replays.popitem(last=False)
        result = await asyncio.to_thread(entry[1].frame, step, omni)
        ready()
        return result

    return routes
