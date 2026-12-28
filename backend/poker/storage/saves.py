"""Save slots own the database identity. The tournament snapshot stays portable."""

import json
import time
import uuid
from dataclasses import dataclass
from unicodedata import category

from ..engine import Game
from ..tournament import Progress


class SaveConflict(ValueError):
    """A list action or an overwrite refers to a superseded slot."""


@dataclass(frozen=True)
class Slot:
    id: str
    # Preserve the original SQLite value for conditional writes, even if a
    # legacy row's timestamp cannot be sent to the browser.
    stamp: int | float | str | bytes | None


def check_spectator(game, spectate):
    # On the bust hand both choices are possible until the player chooses
    # to watch. Every subsequent hand is necessarily a spectator hand.
    player = game.seats[0]
    if (
        type(spectate) is not bool
        or (spectate and not player.rank)
        or (not spectate and player.rank and not player.hole)
    ):
        raise ValueError("观战状态不一致")


def restore(id, state):
    try:
        d = json.loads(state)
        if (
            type(d["version"]) is int
            and d["version"] in (1, 2, 3)
            and type(d["spectate"]) is bool
        ):
            game = Game.restore(d["game"], legacy=d["version"] == 1)
            check_spectator(game, d["spectate"])
            saved = d["progress"] if d["version"] == 3 else None
            if d["version"] == 3 and (
                not isinstance(saved, dict) or "styles" not in d["game"]["settings"]
            ):
                raise ValueError
            progress = Progress.restore(game, saved)
            if saved is None and game.done:
                # Repeatedly opening a legacy finished save keeps its star.
                progress.hand_key = uuid.uuid5(uuid.NAMESPACE_OID, "legacy/" + id).hex
            return game, d["spectate"], progress
    except (
        ValueError,
        KeyError,
        TypeError,
        IndexError,
        AttributeError,
        OverflowError,
        RecursionError,
    ):
        pass
    raise ValueError("存档不存在、已损坏或版本不匹配")


def checked_name(title):
    # Use the same whitespace and Unicode code-point count as the browser.
    name = title.strip(
        "\t\n\v\f\r \xa0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006"
        "\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000\ufeff"
    )
    if not 1 <= len(name) <= 40 or all(category(c) in ("Zs", "Cf") for c in name):
        raise ValueError("存档名称须包含 1–40 个字符")
    if any(category(c) in ("Cc", "Cs", "Zl", "Zp") for c in name):
        raise ValueError("存档名称不能包含换行或控制字符")
    return name


# Legacy rows carry only a generated title and have revision zero. Listing
# never deserializes a hand, reads hole cards or guesses intent from a title.
MAX_DATE_MS = 8_640_000_000_000_000  # JavaScript Date spans ±100 million days.
SUMMARY = f"""
    select s.id, case when typeof(s.stamp) = 'integer'
        and s.stamp between -{MAX_DATE_MS} and {MAX_DATE_MS} then s.stamp end as stamp,
        s.title as summary, m.name, coalesce(m.revision, 0) as revision
    from saves s left join save_meta m on s.id=m.id
"""


def summary(row):
    data = dict(row)
    name = data.pop("name")
    # A damaged label must not prevent browsing or deleting other saves.
    if not isinstance(data["summary"], str) or not data["summary"].strip():
        data["summary"] = "未命名存档"
    if not isinstance(name, str) or not name.strip():
        name = None
    return dict(
        **data,
        title=name if name is not None else data["summary"],
        custom=name is not None,
    )


def check_revision(row, revision):
    if not row or type(revision) is not int or row["revision"] != revision:
        raise SaveConflict("存档已更新或删除，请重新选择")


class SaveSlots:
    def __init__(self, connect):
        self.connect = connect
        with connect() as db:
            # Additive and idempotent. Older readers retain the original
            # four-column schema and see the current generated title.
            db.executescript("""
                create table if not exists saves(id text primary key, stamp integer, title text, state text);
                create table if not exists save_meta(id text primary key, name text, revision integer not null);
            """)

    def write(self, g, spectate, progress=None, *, slot: Slot | None = None) -> Slot:
        g.validate()
        check_spectator(g, spectate)
        if progress is None:
            progress = Progress.begin(g)
            progress.finish(g)
        if not progress.consistent(g):
            raise ValueError("未完成一致的结算，无法保存")
        payload = dict(
            version=3,
            game=g.snapshot(),
            spectate=spectate,
            progress=progress.snapshot(),
        )
        title = f"第 {g.hand} 手 · {len(g.seats)} 人桌 · {g.small}/{g.big}"
        state = json.dumps(payload)
        with self.connect() as db:
            stamp = int(time.time() * 1000)
            if slot is None:
                key = uuid.uuid4().hex
                db.execute(
                    "insert into saves values(?,?,?,?)", (key, stamp, title, state)
                )
            else:
                key = slot.id
                if type(slot.stamp) is int and slot.stamp < MAX_DATE_MS:
                    stamp = max(stamp, slot.stamp + 1)
                # IS compares the exact old timestamp even when it was NULL.
                if not db.execute(
                    "update saves set stamp=?,title=?,state=? where id=? and stamp is ?",
                    (stamp, title, state, key, slot.stamp),
                ).rowcount:
                    raise SaveConflict("原存档已更新或删除，再次保存将新建存档")
                db.execute(
                    """
                    insert into save_meta(id, revision) values(?,1)
                    on conflict(id) do update set revision=revision+1
                """,
                    (key,),
                )
        return Slot(key, stamp)

    def summaries(self):
        with self.connect() as db:
            return [
                summary(r)
                for r in db.execute(SUMMARY + " order by stamp desc,s.rowid desc")
            ]

    def open(self, key, revision=None):
        with self.connect() as db:
            row = db.execute(
                """
                select s.stamp, s.state, coalesce(m.revision, 0) as revision
                from saves s left join save_meta m on s.id=m.id where s.id=?
            """,
                (key,),
            ).fetchone()
        if revision is not None or row is None:
            check_revision(row, revision)
        return restore(key, row["state"]), Slot(key, row["stamp"])

    @staticmethod
    def _lock(db, key, revision):
        db.execute("begin immediate")
        row = db.execute(SUMMARY + " where s.id=?", (key,)).fetchone()
        check_revision(row, revision)

    def rename(self, key, revision, title):
        name = checked_name(title)
        with self.connect() as db:
            self._lock(db, key, revision)
            db.execute(
                "insert or replace into save_meta(id, name, revision) values(?,?,?)",
                (key, name, revision + 1),
            )
            return summary(db.execute(SUMMARY + " where s.id=?", (key,)).fetchone())

    def delete(self, key, revision):
        with self.connect() as db:
            self._lock(db, key, revision)
            db.execute("delete from save_meta where id=?", (key,))
            db.execute("delete from saves where id=?", (key,))
