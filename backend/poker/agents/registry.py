"""Select a local policy once at startup. Both play and review share this choice."""

import logging
import os
from dataclasses import dataclass
from functools import lru_cache
from typing import Callable

from . import local

DEFAULT = "v2"


@dataclass(frozen=True, slots=True)
class Policy:
    version: str
    choose: Callable
    distribution: Callable | None = None


def resolve(name):
    legacy = Policy("hu-street-v1", local.choose)
    if name == "v1":
        return legacy
    if name != "v2":
        raise ValueError("RIVER_POLICY 只能是 v1 或 v2")
    from .v2 import bundle, policy

    try:
        model = bundle.load()
    except (ValueError, TypeError, KeyError, OSError) as exc:
        logging.getLogger(__name__).warning("预训练表不可用，回退 v1 · %s", exc)
        return legacy
    return Policy(model["schema"], policy.choose, policy.distribution)


@lru_cache(maxsize=1)
def current():
    return resolve(os.environ.get("RIVER_POLICY", DEFAULT))
