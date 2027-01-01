"""One bounded career row. Only an explicit star can add a hand record."""

import json
import time
from secrets import token_hex

from ..analysis.archive import preview, summary, title
from ..analysis.career import accumulate
from ..analysis.schema import DamagedCareer, blank, validate_book
from .saves import MAX_DATE_MS


def pack(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


class FavoriteConflict(ValueError):
    """The selected favorite was changed or removed in another window."""


class Journal:
    def __init__(self, connect):
        self.connect = connect
        with connect() as db:
            db.executescript("""
                create table if not exists career(id integer primary key check(id=1),value text not null);
                create table if not exists favorites(
                     id text primary key,stamp integer not null,title text not null,
                     summary text not null,hand text not null);
                create index if not exists newest on favorites(stamp desc);
                create table if not exists favorite_meta(
                     id text primary key,revision text not null);
            """)

    @staticmethod
    def _read(db):
        row = db.execute("select value from career where id=1").fetchone()
        if row is None:
            return blank()
        try:
            book = json.loads(row[0])
        except (ValueError, TypeError, RecursionError) as exc:
            raise DamagedCareer("玩家统计无法读取，原数据已保留") from exc
        # A future schema might be perfectly healthy. Never offer to repair
        # it in a client that cannot understand the format.
        if isinstance(book, dict) and "schema" in book and book["schema"] != 1:
            raise ValueError("请用兼容的版本打开玩家档案")
        try:
            validate_book(book)
        except (
            ValueError,
            KeyError,
            TypeError,
            AttributeError,
            OverflowError,
            RecursionError,
        ) as exc:
            raise DamagedCareer("玩家统计校验失败，原数据已保留") from exc
        return book

    @staticmethod
    def _write(db, book):
        db.execute("insert or replace into career values(1,?)", (pack(book),))

    def record(self, key, generation, result):
        with self.connect() as db:
            db.execute("begin immediate")
            book = self._read(db)
            if book["last"] != key:
                accumulate(book, result, generation != book["generation"])
                book["last"] = key
                self._write(db, book)
            return book["generation"]

    def stats(self):
        with self.connect() as db:
            return self._read(db)

    def clear(self, *, damaged_only=False):
        with self.connect() as db:
            # A delayed confirmation from an old tab may target a row
            # another window has already restored or replaced.
            db.execute("begin immediate")
            try:
                self._read(db)
            except DamagedCareer:
                if not damaged_only:
                    raise
            else:
                if damaged_only:
                    raise ValueError("统计已恢复，请重新打开玩家档案")
            self._write(db, blank(token_hex(8)))

    def star(self, key, payload):
        info = summary(payload)
        with self.connect() as db:
            added = db.execute(
                "insert or ignore into favorites values(?,?,?,?,?)",
                (key, int(time.time() * 1000), title(info), pack(info), pack(payload)),
            )
            if added.rowcount:
                self._revise(db, key)

    @staticmethod
    def _revise(db, key):
        # Restoring a finished save can star the same hand again, even
        # within the same millisecond. An old confirmation must not match.
        revision = token_hex(16)
        db.execute("insert or replace into favorite_meta values(?,?)", (key, revision))
        return revision

    @staticmethod
    def _check(db, key, revision):
        db.execute("begin immediate")
        row = db.execute(
            "select coalesce(revision,'legacy') from favorites "
            "left join favorite_meta using(id) where id=?",
            (key,),
        ).fetchone()
        if not row or revision is not None and revision != row[0]:
            raise FavoriteConflict("收藏已变更或删除，请核对列表后重试")

    def exists(self, key):
        with self.connect() as db:
            return bool(
                db.execute("select 1 from favorites where id=?", (key,)).fetchone()
            )

    def recent(self, offset=0, limit=24):
        with self.connect() as db:
            rows = db.execute(
                "select id,case when typeof(stamp)='integer' then stamp end,"
                "cast(title as blob),cast(summary as blob),coalesce(revision,'legacy') "
                "from favorites left join favorite_meta using(id) "
                "order by stamp desc,favorites.rowid desc limit ? offset ?",
                (limit + 1, offset),
            ).fetchall()
        # Keep pagination tied to stored rows even if a single archive and
        # its thumbnail are both unreadable. Never rewrite a damaged record.
        items = []
        unavailable = 0
        for row in rows[:limit]:
            try:
                items.append(self._item(row))
            except ValueError:
                unavailable += 1
        page = dict(items=items, more=len(rows) > limit)
        if unavailable:
            page["unavailable"] = unavailable
        return page

    def _item(self, row):
        key, stamp, name, raw, revision = row
        try:
            info = preview(json.loads(raw))
        except (ValueError, KeyError, TypeError, OverflowError, RecursionError):
            # A stale or damaged thumbnail need not make the entire page
            # unavailable. Rebuild it on demand without rewriting the archive.
            try:
                info = preview(summary(self.get(key)))
            except (
                ValueError,
                KeyError,
                TypeError,
                ArithmeticError,
                IndexError,
                RecursionError,
            ) as exc:
                raise ValueError("收藏数据异常") from exc
        # Decode each label separately. A damaged label or timestamp must not
        # hide other hands or prevent confirming the intended deletion.
        try:
            label = name.decode("utf8")
        except UnicodeDecodeError:
            label = ""
        if not label.strip() or not label.isprintable():
            label = title(info)
        if stamp is not None and abs(stamp) > MAX_DATE_MS:
            stamp = None
        return dict(id=key, stamp=stamp, title=label, revision=revision, **info)

    def rename(self, key, name, revision=None):
        if (
            not isinstance(name, str)
            or not 1 <= len(name.strip()) <= 60
            or not name.isprintable()
        ):
            raise ValueError("名称须包含 1–60 个可见字符")
        with self.connect() as db:
            self._check(db, key, revision)
            db.execute("update favorites set title=? where id=?", (name.strip(), key))
            return self._revise(db, key)

    def delete(self, key, revision):
        if not revision:
            raise ValueError("请先选择收藏")
        with self.connect() as db:
            self._check(db, key, revision)
            db.execute("delete from favorites where id=?", (key,))
            db.execute("delete from favorite_meta where id=?", (key,))

    def replay_source(self, key):
        # Compare the stored payload before reusing a replay, including old
        # favorites that have no revision and records edited by another process.
        with self.connect() as db:
            row = db.execute("select hand from favorites where id=?", (key,)).fetchone()
        if not row:
            raise ValueError("找不到收藏")
        return row[0]

    def get(self, key):
        return json.loads(self.replay_source(key))
