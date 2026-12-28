"""Transactional local snapshots. Only opaque profile ids are part of a save."""

import hashlib
import json
import os
import sqlite3
import uuid
from contextlib import contextmanager
from pathlib import Path

from ..engine.settings import checked_settings
from .journal import Journal
from .saves import SaveSlots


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
            create table if not exists profiles(id text primary key, name text, url text, model text, secret blob);
            create table if not exists preferences(id integer primary key, config text);
            """)

        self.slots = SaveSlots(self.db)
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
        return self.slots.write(g, spectate, progress).id

    def saves(self):
        return self.slots.summaries()

    def load(self, id):
        return self.resume(id)[:2]

    def resume(self, id):
        return self.slots.open(id)[0]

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
