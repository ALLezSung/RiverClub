"""Transactional local snapshots. Only opaque profile ids are part of a save."""

import json
import os
import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

from ..engine import Game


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

    @contextmanager
    def db(self):
        con = sqlite3.connect(self.path)
        con.row_factory = sqlite3.Row
        try:
            with con:
                yield con
        finally:
            con.close()

    def settings(self, config=None):
        with self.db() as db:
            if config is not None:
                db.execute(
                    "insert or replace into preferences values(1,?)",
                    (json.dumps(config),),
                )
            row = db.execute("select config from preferences").fetchone()
            return json.loads(row[0]) if row else None

    def save(self, g, spectate):
        g.validate()
        id = uuid.uuid4().hex
        payload = dict(version=2, game=g.snapshot(), spectate=spectate)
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
                    "select id,stamp,title from saves order by stamp desc"
                )
            ]

    def load(self, id):
        with self.db() as db:
            row = db.execute("select state from saves where id=?", (id,)).fetchone()
        if row:
            try:
                d = json.loads(row[0])
                if (
                    type(d["version"]) is int
                    and d["version"] in (1, 2)
                    and type(d["spectate"]) is bool
                ):
                    game = Game.restore(d["game"], legacy=d["version"] == 1)
                    if d["spectate"] and not game.seats[0].rank:
                        raise ValueError("观战状态不一致")
                    return game, d["spectate"]
            except (ValueError, KeyError, TypeError, IndexError, AttributeError):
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
