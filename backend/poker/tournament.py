"""Per-tournament numbers. Stored with a snapshot, never fed to a policy."""

from dataclasses import asdict, dataclass
from math import fsum, isclose, isfinite
from secrets import token_hex


@dataclass
class Record:
    hands: int = 0
    wins: int = 0
    bb: float = 0.0

    def credit(self, net, big):
        self.hands += 1
        self.wins += net > 0
        self.bb += net / big

    def valid(self, closed, max_bb):
        if (
            type(self.hands) is not int
            or type(self.wins) is not int
            or not 0 <= self.wins <= self.hands <= closed
            or type(self.bb) not in (float, int)
            or not isfinite(self.bb)
            or abs(self.bb) > self.hands * max_bb
        ):
            return False
        if not self.wins:
            return self.bb <= 0
        return self.wins < self.hands or self.bb > 0

    def public(self, chips, big):
        return dict(
            chips=chips,
            depth=chips / big,
            win_rate=self.wins / self.hands if self.hands else None,
            average=self.bb / self.hands if self.hands else None,
        )


@dataclass
class Progress:
    records: list[Record]
    closed: int
    hand_key: str
    generation: str = ""

    @classmethod
    def begin(cls, g):
        return cls([Record() for _ in g.seats], g.hand - 1, token_hex(16))

    def snapshot(self):
        return asdict(self)

    @classmethod
    def restore(cls, g, raw):
        if raw is None:
            # Never fabricate historical opponents' results in an old save.
            progress = cls.begin(g)
            if g.done:
                progress.closed = g.hand
            return progress
        if (
            not isinstance(raw, dict)
            or not isinstance(raw.get("records"), list)
            or len(raw["records"]) != len(g.seats)
            or any(
                not isinstance(row, dict) or row.keys() != {"hands", "wins", "bb"}
                for row in raw["records"]
            )
        ):
            raise ValueError("比赛进度异常")
        progress = cls(
            [Record(**row) for row in raw["records"]],
            raw.get("closed"),
            raw.get("hand_key"),
            raw.get("generation", ""),
        )
        if not progress.consistent(g):
            raise ValueError("比赛进度异常")
        # A replayed unfinished hand can settle independently of its source.
        if not g.done:
            progress.hand_key = token_hex(16)
        return progress

    def consistent(self, g):
        if (
            len(self.records) != len(g.seats)
            or type(self.closed) is not int
            or self.closed != g.hand - int(not g.done)
            or not isinstance(self.generation, str)
            or len(self.generation) > 16
            or not isinstance(self.hand_key, str)
            or len(self.hand_key) != 32
            or not all(x in "0123456789abcdef" for x in self.hand_key)
        ):
            return False
        # Old saves may start accounting halfway through a tournament. Every
        # seat still in play has participated in all *recorded* hands.
        max_bb = len(g.seats) * g.settings["stack"] / (2 * g.settings["small"])
        if not all(
            isinstance(r, Record) and r.valid(self.closed, max_bb) for r in self.records
        ):
            return False
        played = max(r.hands for r in self.records)
        for seat, record in zip(g.seats, self.records, strict=True):
            if not seat.hole:
                continue
            if record.hands != played:
                return False
            if g.done and played:
                net = seat.won - seat.paid
                if not 0 <= record.wins - int(net > 0) < played:
                    return False
                if played == 1 and not isclose(record.bb, net / g.big):
                    return False
        # Each hand is zero-sum even after a blind increase. Allow roundoff
        # from adding quotients at different levels, including large stacks.
        return abs(fsum(r.bb for r in self.records)) <= 1e-7 * played

    def finish(self, g):
        if not g.done or self.closed >= g.hand:
            return False
        for seat, record in zip(g.seats, self.records, strict=True):
            if seat.hole:
                record.credit(seat.won - seat.paid, g.big)
        self.closed = g.hand
        return True

    def next_hand(self):
        self.hand_key = token_hex(16)
