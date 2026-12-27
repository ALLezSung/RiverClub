"""Bound model I/O independently of the session's turn and save lifecycle."""

import asyncio
from time import monotonic


def _discard_result(task):
    if not task.cancelled():
        task.exception()


async def before_deadline(request, profile, view, deadline):
    remaining = deadline - monotonic()
    if remaining <= 0:
        raise TimeoutError
    task = asyncio.create_task(request(profile, view))
    try:
        ready, _ = await asyncio.wait({task}, timeout=remaining)
        if not ready or task.cancelled() or monotonic() >= deadline:
            raise TimeoutError
        return task.result()
    finally:
        # Cancellation of a transport may take longer than the decision budget.
        # Never join an overdue task or let it commit a decision.
        task.add_done_callback(_discard_result)
        if not task.done():
            task.cancel()
