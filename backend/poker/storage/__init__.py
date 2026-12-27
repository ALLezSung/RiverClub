"""Transactional local snapshots. Only opaque profile ids are part of a save."""

import hashlib
import json
import os
import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

from ..engine import Game
from ..engine.settings import checked_settings
from ..tournament import Progress
from .journal import Journal


def windows_secret(value, decrypt=False):
    import ctypes as ct
    from ctypes.wintypes import DWORD

    class Blob(ct.Structure):
        _fields_ = [("size", DWORD), ("data", ct.c_void_p)]

    data = ct.create_string_buffer(value)
    src, dst = Blob(len(value), ct.addressof(data)), Blob()
    dll = ct.windll.crypt32
    func = dll.CryptUnprotectData if decrypt else dll.CryptProtectData
    if not func(ct.byref(src), None, None, None, None, 1, ct.byref(dst)):
        raise ct.WinError()
    try:
        return ct.string_at(dst.data, dst.size)
    finally:
        ct.windll.kernel32.LocalFree(ct.c_void_p(dst.data))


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


class SettingsConflict(ValueError):
    """A stale settings dialog must not restore a superseded model selection."""


def settings_version(settings):
    encoded = json.dumps(settings, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


class Store:
    def __init__(self, path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self.keys = {}
        with self.db() as db:
            db.executescript("""
            create table if not exists saves(id text primary key, stamp integer, title text, state text);
            create table if not exists profiles(id text primary key, name text, url text, model text, secret blob);
            create table if not exists preferences(id integer primary key, config text);
            """)

        self.journal = Journal(self.db)

    @contextmanager
    def db(self):
        con = sqlite3.connect(self.path)
        con.row_factory = sqlite3.Row
        try:
            with con:
                yield con
        finally:
            con.close()

    def settings(self, config=None, *, expected=None, implicit=False):
        with self.db() as db:
            if config is not None:
                config = checked_settings(config, preferences=True)
                db.execute("begin immediate")
            row = db.execute("select config from preferences where id=1").fetchone()
            try:
                previous = (
                    checked_settings(json.loads(row[0]), preferences=True)
                    if row
                    else None
                )
            except (TypeError, ValueError, RecursionError):
                # The UI can offer defaults and still save an explicit repair.
                # Starting a tournament must not silently replace a broken row.
                if implicit:
                    return config
                previous = None
            if config is None or config == previous:
                return previous
            if expected is not None and expected != settings_version(previous):
                raise SettingsConflict(
                    "另一窗口已修改游戏设置，请关闭并重新打开设置后再保存"
                )
            db.execute(
                "insert or replace into preferences values(1,?)",
                (json.dumps(config),),
            )
            return config

    def effects(self, values=None):
        with self.db() as db:
            if values is not None:
                db.execute(
                    "insert or replace into preferences values(2,?)",
                    (json.dumps(values),),
                )
            row = db.execute("select config from preferences where id=2").fetchone()
        return json.loads(row[0]) if row else {}

    def save(self, g, spectate, progress=None):
        g.validate()
        check_spectator(g, spectate)
        id = uuid.uuid4().hex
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
        with self.db() as db:
            db.execute(
                "insert into saves values(?,?,?,?)",
                (id, int(time.time() * 1000), title, json.dumps(payload)),
            )
        return id

    def saves(self):
        with self.db() as db:
            return [
                dict(r)
                for r in db.execute(
                    "select id,stamp,title from saves order by stamp desc, rowid desc"
                )
            ]

    def load(self, id):
        return self.resume(id)[:2]

    def resume(self, id):
        with self.db() as db:
            row = db.execute("select state from saves where id=?", (id,)).fetchone()
        if row:
            try:
                d = json.loads(row[0])
                if (
                    type(d["version"]) is int
                    and d["version"] in (1, 2, 3)
                    and type(d["spectate"]) is bool
                ):
                    game = Game.restore(d["game"], legacy=d["version"] == 1)
                    check_spectator(game, d["spectate"])
                    saved = d["progress"] if d["version"] == 3 else None
                    if d["version"] == 3 and (
                        not isinstance(saved, dict)
                        or "styles" not in d["game"]["settings"]
                    ):
                        raise ValueError
                    progress = Progress.restore(game, saved)
                    if saved is None and game.done:
                        # Repeatedly opening a legacy finished save keeps its star.
                        progress.hand_key = uuid.uuid5(
                            uuid.NAMESPACE_OID, "legacy/" + id
                        ).hex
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

    def profiles(self):
        with self.db() as db:
            return [
                dict(r) for r in db.execute("select id,name,url,model from profiles")
            ]

    def set_profile(self, name, url, model, key):
        id = uuid.uuid4().hex
        if os.name == "nt":
            secret = windows_secret(key.encode()) if key else b""
        else:
            self.keys[id] = key
            secret = b""
        with self.db() as db:
            db.execute(
                "insert into profiles values(?,?,?,?,?)", (id, name, url, model, secret)
            )
        return id

    def profile(self, id):
        with self.db() as db:
            row = db.execute("select * from profiles where id=?", (id,)).fetchone()
        if not row:
            raise ValueError("模型配置不存在")
        key = (
            windows_secret(row["secret"], True).decode()
            if row["secret"]
            else self.keys.get(id, "")
        )
        return dict(url=row["url"], key=key, model=row["model"])
