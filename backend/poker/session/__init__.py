"""Only Session commits decisions. External I/O never owns the game state."""

import asyncio
import random
import secrets
from contextlib import contextmanager
from copy import deepcopy
from time import monotonic

from ..agents import model
from ..agents.randomness import decision_seed
from ..agents.registry import current
from ..analysis.archive import capture
from ..analysis.career import Result
from ..analysis.schema import DamagedCareer
from ..engine import Game, InvalidAction
from ..engine.settings import draw_settings
from ..storage.saves import SaveConflict
from ..tournament import Progress
from .decisions import before_deadline
from .delivery import PendingSave, enqueue
from .events import Before
from .feed import HandFeed


class AccountingError(ValueError):
    """No action has been published and the prior position remains playable."""


class Session:
    def __init__(
        self,
        store,
        decide=model.request,
        timeout=12,
        delay=lambda: random.uniform(1, 3),
        local_choice=None,
    ):
        self.instance = secrets.token_hex(8)
        self.policy = current()
        self.local_choice = local_choice or self.policy.choose
        self.store = store
        self.decide = decide
        self.timeout = timeout
        self.delay = delay
        self.clients = set()
        self._activity = asyncio.Event()
        self.game = None
        self.slot = None
        self.saved_position = None
        self.save_error = ""
        self.auto_blocked = False
        self.autosave = True
        self.save_interval = 1
        self.task = None
        self.pending = None
        self.revision = 0
        self.last_input = 0
        self.epoch = secrets.token_hex(8)
        self.fast = self.spectate = False
        self.notice = ""
        self.progress = None
        self.feed = HandFeed()
        self.speed = 1.0
        self.batch = []
        self.runout_start = None
        self.starred = False

    @property
    def version(self):
        return f"{self.epoch}-{self.revision}"

    def _position(self):
        # The decision sequence is append-only within one hand. Reveals and
        # favorites do not change what would be restored by loading the slot.
        return self.game.hand, len(self.game.events), self.spectate

    @property
    def saved_hand(self):
        return self.saved_position[0] if self.saved_position else None

    def state(self):
        return dict(
            instance=self.instance,
            revision=self.revision,
            version=self.version,
            game=self.feed.view(self.game) if self.game else None,
            spectate=self.spectate,
            starred=self.starred,
            fast=self.fast,
            saving=bool(self.pending),
            saved_hand=self.saved_hand if self.feed.reveal is None else None,
            saved_current=(
                self.feed.reveal is None
                and self.saved_position is not None
                and self.saved_position == self._position()
            ),
            save_error=self.save_error if self.feed.reveal is None else "",
            notice=self.notice,
        )

    def response(self):
        # Initial menu and new subscriptions never contain past cues.
        return {**self.state(), "cues": self.batch}

    def seat_info(self, index, epoch, hidden=False):
        g = self.game
        if not g or epoch != self.epoch or not 1 <= index < len(g.seats):
            raise ValueError("当前席位不存在")
        seat = g.seats[index]
        if hidden:
            return dict(
                mode="ai" if seat.mode.startswith("ai:") else seat.mode,
                style=g.settings["styles"][index - 1],
            )
        records = self.feed.records or self.progress.records
        chips = seat.chips - (seat.won if self.feed.reveal is not None else 0)
        return records[index].public(chips, g.big)

    @contextmanager
    def subscribe(self):
        q = asyncio.Queue(maxsize=8)
        self.clients.add(q)
        self._activity.set()
        try:
            q.put_nowait(self.state())
            yield q
        finally:
            self.clients.discard(q)

    def report(self, cues=None):
        self.batch = cues or []
        self.revision += 1
        self._activity.set()
        if self.clients:
            self.broadcast(self.response())

    def broadcast(self, message):
        for q in self.clients:
            enqueue(q, message)

    def replace(self, g=None, spectate=False, progress=None, *, new=False, slot=None):
        if self.pending:
            raise ValueError("当前正在等待存档完成")
        # Read everything the replacement needs before retiring a live game.
        # A failed favorite lookup must leave its turn, epoch and task intact.
        next_progress = progress or (Progress.begin(g) if g else None)
        starred = bool(
            g and progress and g.done and self.store.journal.exists(progress.hand_key)
        )
        if self.task:
            self.task.cancel()
        self.game, self.spectate, self.fast = g, spectate, False
        self.slot = slot
        self.saved_position = self._position() if slot else None
        self.save_error = ""
        self.auto_blocked = False
        self.epoch = secrets.token_hex(8)
        self.notice = ""
        self.feed = HandFeed()
        self.runout_start = None
        self.progress, self.starred = next_progress, starred
        self.task = asyncio.create_task(self.run()) if g else None
        if new:
            self._publish(None)
        else:
            self.report()

    def _publish(self, before):
        g = self.game
        if not self.progress:
            self.progress = Progress.begin(g)
        # Prepare all projections privately. Neither a reveal nor its sounds
        # are visible until the accounting transaction has succeeded.
        feed = HandFeed()
        cues = feed.commit(g, before, self.progress.records, self.fast)
        settled = g.done and self.progress.closed < g.hand
        if settled:
            hand = Result.from_game(g)
            if hand:
                try:
                    self.progress.generation = self.store.journal.record(
                        self.progress.hand_key, self.progress.generation, hand
                    )
                except DamagedCareer as exc:
                    raise AccountingError(
                        "统计损坏，已保留行动前的牌局。请保存游戏并在玩家档案中处理"
                    ) from exc
                except Exception as exc:
                    raise AccountingError(
                        "统计未能写入，已保留行动前的牌局，请重试"
                    ) from exc
            self.progress.finish(g)
        self.feed = feed
        self.runout_start = self.revision + 1 if feed.reveal is not None else None
        self._save_after_action(settled)
        self.report(cues)

    @contextmanager
    def _checkpoint(self):
        # A session owns exactly one live Game object. Preserve its identity
        # for a pending bot turn, while keeping a reversible copy of the hand.
        g = self.game
        if g.seats[0].rank:
            yield  # watching and fast-forward cannot write a career entry
            return
        old = deepcopy(g)
        progress = deepcopy(self.progress)
        starred, notice = self.starred, self.notice
        try:
            yield
        except AccountingError:
            vars(g).update(vars(old))
            self.progress, self.starred, self.notice = progress, starred, notice
            raise

    def _next(self):
        with self._checkpoint():
            self.game.start()
            self.progress.next_hand()
            self.starred = False
            self.notice = ""
            self._publish(None)

    def _act(self, choice, fallback=None, notice=""):
        with self._checkpoint():
            before = Before.capture(self.game)
            try:
                self.game.act(*choice)
            except InvalidAction:
                if fallback is None:
                    raise
                self.game.act(*fallback)
                notice = "非法动作，已自动过牌或弃牌"
            self.notice = notice
            self._publish(before)

    def _same_hand(self, cmd, earliest):
        # Timers and opponents may advance a hand while a click is in flight.
        version = cmd.get("version")
        if (
            earliest is None
            or not self.game
            or type(cmd.get("hand")) is not int
            or self.game.hand != cmd["hand"]
            or not isinstance(version, str)
        ):
            return False
        epoch, _, revision = version.partition("-")
        return (
            epoch == self.epoch
            and revision.isascii()
            and revision.isdecimal()
            and len(revision) <= 18
            and earliest <= int(revision) <= self.revision
        )

    def command(self, cmd):
        previous = self.revision
        self._apply(cmd)
        if self.revision != previous:
            self.last_input = self.revision

    def _apply(self, cmd):
        op = cmd["op"]
        g = self.game
        if op == "skip" and "hand" in cmd:
            if not self._same_hand(cmd, self.runout_start):
                raise ValueError("跑牌已经切换")
            if self.feed.reveal is None:
                return  # already revealed or skipped by a second window
        elif cmd.get("version") != self.version:
            # Confirming exit can race an automatic move. Never dismiss
            # anything another player window has done, nor a different hand.
            if op != "menu" or not self._same_hand(cmd, self.last_input):
                raise ValueError("牌局已更新，请查看当前行动")
        if self.pending:
            raise ValueError("正在保存")
        if op == "new":
            config = draw_settings(cmd["settings"], secrets.choice)
            game = Game(config, secrets.randbits(128))
            self.store.settings(
                cmd["settings"],
                expected=cmd.get("settings_version"),
                implicit="settings_version" not in cmd,
            )
            self.replace(game, new=True)
            return
        if op == "load":
            snapshot, slot = self.store.slots.open(cmd["id"], cmd.get("revision"))
            self.replace(*snapshot, slot=slot)
            return
        if op == "menu" and self.save_error:
            # Save errors are withheld during a runout. Reveal the result
            # before accepting a decision to abandon an unsaved hand.
            if self.feed.reveal is not None:
                op = "skip"
            elif cmd.get("version") != self.version:
                raise ValueError(self.save_error)
        if op == "menu":
            self.replace()
            return
        if not g:
            raise ValueError("没有进行中的比赛")
        if self.feed.reveal is not None:
            if op != "skip":
                raise ValueError("请等待演出或跳过")
            self.notice = ""
            self.feed.step(g, skip=True)
            self.report([dict(kind="skip")])
            return
        if op == "star" and g.done and (not self.fast or len(g.alive()) == 1):
            self.store.journal.star(self.progress.hand_key, capture(g))
            self.starred = True
            self.notice = ""
            self.report()
            return
        if op == "act" and g.actor == 0:
            self._act((cmd["action"], cmd.get("to", 0)))
            return
        if op == "next" and g.done and not g.seats[0].rank:
            self._next()
            return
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
        if self.pending is not None:
            return await self.pending.wait(version, self.version)
        if (
            g is None
            or version != self.version
            or (self.fast and not (g.done and len(g.alive()) == 1))
        ):
            raise ValueError("无法保存此牌局")
        if (
            not g.done
            and g.seats[g.actor].mode.startswith("ai:")
            and not (self.task and self.task.done())
        ):
            self.pending = PendingSave(version)
            self.report()
            return await self.pending.wait(version, self.version)
        previous, saved = self.save_error, self.saved_position
        try:
            return self._persist()
        finally:
            # Invalidate same-version retries on conflict. Ordinary saves
            # keep the current revision and never replay a presentation.
            if self.save_error != previous:
                self.report()
            elif (
                self.saved_position != saved
                and self.feed.reveal is None
                and self.clients
            ):
                # Update other windows without changing the decision or
                # replaying the latest animation.
                self.broadcast(self.state())

    def _persist(self, *, automatic=False):
        # Bind only after commit, including when the HTTP caller disconnected
        # while a model turn was pending.
        try:
            self.slot = self.store.slots.write(
                self.game, self.spectate, self.progress, slot=self.slot
            )
        except SaveConflict as exc:
            self.slot = self.saved_position = None
            self.auto_blocked = True
            self.save_error = str(exc)
            if not automatic:
                raise
        except Exception:
            # A save failure cannot undo a hand already in the journal.
            self.save_error = (
                "自动保存失败，请手动保存" if automatic else "保存失败，请重试"
            )
            if not automatic:
                raise
        else:
            self.saved_position = self._position()
            self.auto_blocked = False
            self.save_error = ""
            return self.slot.id

    def _save_after_action(self, settled):
        if self.pending:
            # Share the model's committed decision with all waiting callers
            # and the interval save. Never write a second time on failure.
            waiting, self.pending = self.pending, None
            waiting.persist(self._persist)
            return
        if not settled or self.auto_blocked:
            return
        g = self.game
        if len(g.alive()) == 1:
            # Finish an existing slot even when periodic saves are off.
            due = self.autosave or self.slot is not None
        else:
            knocked_out = g.seats[0].rank and not self.spectate
            due = (
                self.autosave
                and not self.fast
                and (knocked_out or g.hand % self.save_interval == 0)
            )
        if due:
            self._persist(automatic=True)

    async def bot(self):
        g = self.game
        i = g.actor
        epoch = self.epoch
        mode = g.seats[i].mode
        v = g.view(i)
        v["style"] = g.settings["styles"][i - 1]
        t = monotonic()
        pause = self.delay()
        fallback = ("check" if v["legal"]["check"] else "fold", 0)
        notice = ""
        remote = mode.startswith("ai:") and not self.fast
        if remote:
            try:
                choice = await before_deadline(
                    self.decide, self.store.profile(mode[3:]), v, t + self.timeout
                )
            except Exception:
                choice = fallback
                notice = "未收到有效动作，已自动过牌或弃牌"
        else:
            if mode.startswith("ai:"):
                mode = "hard"
            choice = self.local_choice(
                v, mode, decision_seed(g.seed, g.hand, len(g.events))
            )
        if not self.fast:
            await asyncio.sleep(max(0, pause - (monotonic() - t)))
        if epoch != self.epoch or g.actor != i or (remote and self.fast):
            return
        try:
            self._act(choice, fallback, notice)
        except AccountingError:
            # Retry only the local commit. Never request another model answer
            # or restart the original deadline for a transient write failure.
            await asyncio.sleep(0.25)
            if epoch == self.epoch and g.actor == i and not (remote and self.fast):
                self._act(choice, fallback, notice)

    async def run(self):
        try:
            await self._advance()
        except Exception as exc:
            if self.pending:
                self.pending.abort()
                self.pending = None
            self.notice = (
                str(exc)
                if isinstance(exc, AccountingError)
                else "牌局暂停，请返回主菜单重新加载"
            )
            self.report()
            raise

    async def _wait_for_activity(self):
        # The single session task checks its predicate and clears the event
        # without yielding. A new subscriber or a published change wakes it.
        self._activity.clear()
        await self._activity.wait()

    async def _advance(self):
        g = self.game
        while self.game is g:
            if (not self.clients and not self.pending) or g.actor == 0:
                await self._wait_for_activity()
                continue
            elif self.feed.reveal is not None:
                feed = self.feed
                start = monotonic()
                await asyncio.sleep(0.035)
                if self.clients and feed is self.feed and feed.reveal is not None:
                    feed.wait -= (monotonic() - start) * self.speed
                    if feed.wait <= 0:
                        self.report(feed.step(g))
            elif self.feed.lead_in > 0 and not (self.pending or self.fast):
                feed, start = self.feed, monotonic()
                await asyncio.sleep(0.035)
                if self.clients and feed is self.feed:
                    feed.lead_in -= (monotonic() - start) * self.speed
            elif g.done:
                if len(g.alive()) == 1:
                    return
                if not self.spectate:
                    await self._wait_for_activity()
                    continue
                if not self.fast:
                    # Spectators see the full payout of multi-pot hands.
                    left = 1.95 + 0.75 * len(g.pots) + 0.8 * (len(g.alive()) == 2)
                    while left > 0 and g.done and self.game is g:
                        if not self.clients:
                            await self._wait_for_activity()
                            continue
                        start = monotonic()
                        await asyncio.sleep(0.06)
                        if self.clients:
                            left -= (monotonic() - start) * self.speed
                if g.done and self.clients:
                    self._next()
            else:
                await self.bot()
            if self.fast:
                await asyncio.sleep(0.001)
            else:
                await asyncio.sleep(0)
