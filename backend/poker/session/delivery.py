"""Delivery to connected windows, including slow or disconnected callers."""

import asyncio

from ..storage.saves import SaveConflict


def enqueue(queue: asyncio.Queue, frame: dict) -> None:
    """On overflow keep the last full snapshot of *each* independent stream.

    A slider can send many preference changes while the game is waiting for the
    user. Losing that single game packet would otherwise stall the other window
    indefinitely. Conversely, fast-forward must not erase preference updates.
    Never animate an isolated action after dropping its predecessors.
    """
    if not queue.full():
        queue.put_nowait(frame)
        return

    def stream(message):
        return "effects" if "effects" in message else "game"

    latest = {}
    while not queue.empty():
        previous = queue.get_nowait()
        queue.task_done()
        latest[stream(previous)] = previous
    latest[stream(frame)] = frame
    if "game" in latest:
        game = latest["game"].copy()
        game.pop("cues", None)
        queue.put_nowait(game)
    if "effects" in latest:
        queue.put_nowait(latest["effects"])


class PendingSave:
    """A model turn owns one save even if multiple HTTP callers come and go."""

    def __init__(self, requested_version: str):
        self.requested_version = requested_version
        self.result = asyncio.get_running_loop().create_future()
        # An interrupted connection must neither cancel a requested save nor
        # leave an unobserved Future exception if writing to disk later fails.
        self.result.add_done_callback(
            lambda f: None if f.cancelled() else f.exception()
        )

    async def wait(self, version: str, published_version: str) -> str:
        # Announcing "saving" increments the revision. Both this new version
        # and the immediately preceding, identical decision are valid.
        if version not in (self.requested_version, published_version):
            raise ValueError("无法保存此牌局")
        return await asyncio.shield(self.result)

    def persist(self, write):
        try:
            key = write()
        except SaveConflict as exc:
            self.result.set_exception(exc)
        except Exception:
            self.result.set_exception(ValueError("写入失败，原存档未改变"))
        else:
            self.result.set_result(key)

    def abort(self):
        self.result.set_exception(ValueError("行动未完成，未写入存档"))
