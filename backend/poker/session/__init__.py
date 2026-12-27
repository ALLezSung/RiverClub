"""Only Session commits decisions. External I/O never owns the game state."""

import asyncio
import random
import secrets
from contextlib import contextmanager
from time import monotonic

from ..agents import local, model
from ..engine import Game, InvalidAction
from .decisions import before_deadline


class Session:
    def __init__(
        self,
        store,
        decide=model.request,
        timeout=12,
        delay=lambda: random.uniform(1, 3),
        local_choice=local.choose,
    ):
        self.instance = secrets.token_hex(8)
        self.local_choice = local_choice
        self.store = store
        self.decide = decide
        self.timeout = timeout
        self.delay = delay
        self.clients = set()
        self.game = None
        self.task = None
        self.pending = None
        self.revision = 0
        self.epoch = secrets.token_hex(8)
        self.fast = self.spectate = False
        self.notice = ""

    @property
    def version(self):
        return f"{self.epoch}-{self.revision}"

    def state(self):
        return dict(
            instance=self.instance,
            revision=self.revision,
            version=self.version,
            game=self.game.view() if self.game else None,
            spectate=self.spectate,
            fast=self.fast,
            saving=bool(self.pending),
            notice=self.notice,
        )

    @contextmanager
    def subscribe(self):
        q = asyncio.Queue(maxsize=1)
        self.clients.add(q)
        try:
            q.put_nowait(self.state())
            yield q
        finally:
            self.clients.discard(q)

    def report(self):
        self.revision += 1
        for q in self.clients:
            if q.full():
                q.get_nowait()
            q.put_nowait(self.state())

    def replace(self, g=None, spectate=False):
        if self.pending:
            raise ValueError("当前正在等待存档完成")
        if self.task:
            self.task.cancel()
        self.game, self.spectate, self.fast = g, spectate, False
        self.epoch = secrets.token_hex(8)
        self.notice = ""
        self.task = asyncio.create_task(self.run()) if g else None
        self.report()

    def command(self, cmd):
        op = cmd["op"]
        g = self.game
        if cmd.get("version") != self.version:
            raise ValueError("牌局已更新，请查看当前行动")
        if self.pending:
            raise ValueError("正在保存")
        if op == "new":
            self.store.settings(cmd["settings"])
            self.replace(Game(cmd["settings"], secrets.randbits(128)))
            return
        if op == "load":
            self.replace(*self.store.load(cmd["id"]))
            return
        if op == "menu":
            self.replace()
            return
        if not g:
            raise ValueError("没有进行中的比赛")
        if op == "act" and g.actor == 0:
            g.act(cmd["action"], cmd.get("to", 0))
        elif op == "next" and g.done and not g.seats[0].rank:
            g.start()
        elif (
            op in ("watch", "fast")
            and g.seats[0].rank
            and len(g.alive()) > 1
            and not self.fast
            and (op == "fast" or not self.spectate)
        ):
            self.spectate = True
            self.fast = op == "fast"
            if self.fast and self.task:
                # Stop any in-flight model request or pacing delay before simulation.
                self.task.cancel()
                self.epoch = secrets.token_hex(8)
                self.task = asyncio.create_task(self.run())
        else:
            raise ValueError("当前不能进行此操作")
        self.notice = ""
        self.report()

    async def save(self, version):
        g = self.game
        if g is None or version != self.version or self.fast:
            raise ValueError("无法保存此牌局")
        if not g.done and g.seats[g.actor].mode.startswith("ai:"):
            if self.pending is None:
                self.pending = asyncio.get_running_loop().create_future()
                self.report()
            return await asyncio.shield(self.pending)
        return self.store.save(g, self.spectate)

    def finish_pending(self):
        if self.pending:
            f, self.pending = self.pending, None
            try:
                f.set_result(self.store.save(self.game, self.spectate))
            except Exception:
                f.set_exception(ValueError("写入失败，原存档未改变"))

    async def bot(self):
        g = self.game
        i = g.actor
        epoch = self.epoch
        mode = g.seats[i].mode
        v = g.view(i)
        t = monotonic()
        pause = self.delay()
        fallback = ("check" if v["legal"]["check"] else "fold", 0)
        self.notice = ""
        remote = mode.startswith("ai:") and not self.fast
        if remote:
            try:
                choice = await before_deadline(
                    self.decide, self.store.profile(mode[3:]), v, t + self.timeout
                )
            except Exception:
                choice = fallback
                self.notice = "模型未返回有效动作，已自动过牌或弃牌"
        else:
            if mode.startswith("ai:"):
                mode = "hard"
            choice = self.local_choice(v, mode, f"{g.seed}/{g.hand}/{len(g.events)}")
        if not self.fast:
            await asyncio.sleep(max(0, pause - (monotonic() - t)))
        if epoch != self.epoch or g.actor != i or (remote and self.fast):
            return
        try:
            g.act(*choice)
        except InvalidAction:
            g.act(*fallback)
            self.notice = "非法动作，已自动过牌或弃牌"
        self.finish_pending()
        self.report()

    async def run(self):
        try:
            await self._advance()
        except Exception:
            if self.pending:
                self.pending.set_exception(ValueError("行动未完成，未写入存档"))
                self.pending = None
            self.notice = "牌局暂停，请返回主菜单重新加载"
            self.report()
            raise

    async def _advance(self):
        g = self.game
        while self.game is g:
            if (not self.clients and not self.pending) or g.actor == 0:
                await asyncio.sleep(0.08)
            elif g.done:
                if len(g.alive()) == 1:
                    return
                if not self.spectate:
                    await asyncio.sleep(0.1)
                    continue
                if not self.fast:
                    await asyncio.sleep(2.6)
                if g.done:
                    g.start()
                    self.report()
            else:
                await self.bot()
            await asyncio.sleep(0.001 if self.fast else 0.02)
