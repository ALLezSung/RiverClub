"""Deterministic tournament rules. Only view() may cross a player's information boundary."""

from dataclasses import asdict, dataclass, field
from random import Random

from .settings import BET_CAP, checked_settings
from .settlement import settle
from .snapshot import restore_hand

DECK = [r + s for r in "23456789TJQKA" for s in "shdc"]
LEVELS = [100, 150, 200, 300, 500, 800, 1000, 1500, 2000, 3000, 5000, 8000]
NAMES = (
    "Milo Cleo Ace Wolf Kai Luna Nova Echo Jett Ada Rio Ivy Ash Ben Opal Moss".split()
)


@dataclass
class Seat:
    name: str
    mode: str
    chips: int
    hole: list[str] = field(default_factory=list)
    paid: int = 0
    bet: int = 0
    folded: bool = False
    faced: int = -1
    action: str = ""
    rank: int = 0
    won: int = 0
    label: str = ""


class InvalidAction(ValueError):
    """Rejected before chips or events change."""


class Game:
    def __init__(self, settings, seed):
        self.settings = checked_settings(settings)
        self.seed = seed
        rng = Random(seed)
        names = ["你"] + rng.sample(NAMES, len(settings["bots"]))
        self.seats = [
            Seat(name, mode, settings["stack"])
            for name, mode in zip(names, ["human"] + settings["bots"])
        ]
        self.hand = 0
        self.dealer = rng.randrange(len(names))
        self.start()

    def snapshot(self):
        from copy import deepcopy

        state = {k: deepcopy(v) for k, v in vars(self).items() if k != "seats"}
        return {**state, "seats": [asdict(s) for s in self.seats]}

    @classmethod
    def restore(cls, state, *, legacy=False):
        return restore_hand(cls, Seat, state, legacy)

    def validate(self):
        cards = (
            self.deck + self.board + self.burn + [c for s in self.seats for c in s.hole]
        )
        total = sum(s.chips + (0 if self.done else s.paid) for s in self.seats)
        if (
            sorted(cards) != sorted(DECK)
            or total != self.settings["stack"] * len(self.seats)
            or any(s.chips < 0 or s.paid < 0 or s.bet > s.paid for s in self.seats)
            or (not self.done and self.actor not in self.active())
        ):
            raise ValueError("无效存档或牌局状态")

    def order(self, after):
        n = len(self.seats)
        return [(after + i + 1) % n for i in range(n)]

    def alive(self):
        return [i for i, s in enumerate(self.seats) if not s.rank]

    def active(self):
        return [
            i for i in self.alive() if not self.seats[i].folded and self.seats[i].chips
        ]

    def contenders(self):
        return [i for i in self.alive() if not self.seats[i].folded]

    def start(self):
        seats = self.seats
        live = self.alive()
        if self.hand:
            if not self.done or len(live) < 2:
                raise ValueError("当前不能开始下一手")
            prior = self.bb
            self.bb = next(i for i in self.order(prior) if i in live)
            if len(live) == 2:
                self.dealer = self.sb = next(i for i in live if i != self.bb)
            else:
                # Dead button: when the previous big blind busts the small blind is empty.
                self.dealer = self.sb if self.sb >= 0 else (prior - 1) % len(seats)
                self.sb = prior if prior in live else -1
        else:
            self.sb = self.dealer if len(live) == 2 else (self.dealer + 1) % len(live)
            self.bb = (self.sb + 1) % len(live)
        self._deal()

    def _deal(self, deck=None):
        seats = self.seats
        live = self.alive()
        gap = self.settings["interval"]
        self.level = self.hand // gap if gap else 0
        self.hand += 1
        factor = LEVELS[self.level % len(LEVELS)] * 100 ** min(
            self.level // len(LEVELS), 5
        )
        self.small = min(
            self.settings["small"] * factor // 100, self.settings["stack"] * len(seats)
        )
        self.big = 2 * self.small
        self.board, self.burn, self.events, self.pots = [], [], [], []
        if deck is None:
            self.deck = DECK.copy()
            Random(f"{self.seed}-{self.hand}").shuffle(self.deck)
        else:
            self.deck = deck
        self.done = self.show = False
        self.street = 0
        self.nbet = 1
        self.top = self.inc = self.big
        for i, s in enumerate(seats):
            s.bet = s.paid = s.won = 0
            s.action = s.label = ""
            s.folded = False
            s.hole = []
            s.faced = -1
        for _ in range(2):
            for i in self.order(self.dealer):
                if i in live:
                    seats[i].hole.append(self.deck.pop())
        if self.sb >= 0:
            self.pay(self.sb, self.small, "SB")
        self.pay(self.bb, self.big, "BB")
        self.advance(self.bb)

    def pay(self, i, value, name):
        s = self.seats[i]
        amount = min(s.chips, value - s.bet)
        s.chips -= amount
        s.bet += amount
        s.paid += amount
        s.action = "All in" if not s.chips else name
        self.events.append([self.street, i, s.action, s.bet])

    def legal(self):
        if self.done:
            return {}
        s = self.seats[self.actor]
        cost = max(0, self.top - s.bet)
        maximum = s.bet + s.chips
        minimum = self.top + self.inc if self.top else self.big
        right = s.faced < 0 or self.top - s.faced >= self.inc
        can_raise = (
            right
            and self.nbet < BET_CAP
            and maximum > self.top
            and len(self.active()) > 1
        )
        return dict(
            call=min(cost, s.chips),
            check=not cost,
            fold=bool(cost),
            minimum=minimum if can_raise and maximum >= minimum else None,
            maximum=maximum,
            allin=can_raise or s.chips <= cost,
        )

    def act(self, action, to=0):
        if self.done:
            raise ValueError("本手已结束")
        i = self.actor
        s = self.seats[i]
        legal = self.legal()
        shove = action == "allin" and legal["allin"]
        if shove:
            to = legal["maximum"]
            action = "raise" if to > self.top else "call"
        if action == "fold" and legal["fold"]:
            s.folded = True
            s.action = "Fold"
            self.events.append([self.street, i, s.action, s.bet])
        elif action == "check" and legal["check"]:
            self.pay(i, s.bet, "Check")
        elif action == "call" and legal["call"]:
            self.pay(i, self.top, "Call")
        elif (
            action == "raise"
            and type(to) is int
            and (
                (legal["minimum"] and legal["minimum"] <= to <= legal["maximum"])
                or shove
            )
        ):
            diff = to - self.top
            self.pay(i, to, "Raise" if self.top else "Bet")
            # A short opening wager is still the first bet. A short *raise*
            # does not consume another slot or reduce the full-raise increment.
            if diff >= self.inc or self.top == 0:
                self.nbet += 1
            self.inc = max(self.inc, diff)
            self.top = to
        else:
            raise InvalidAction("不合法的行动或金额")
        s.faced = self.top
        self.advance(i)

    def advance(self, after):
        while len(self.contenders()) > 1:
            active = self.active()
            if len(active) == 1:
                # No empty side pot against opponents who are already all in.
                self.top = max(self.seats[i].bet for i in self.contenders())
            for i in self.order(after):
                s = self.seats[i]
                if i in active and (
                    s.bet < self.top or (s.faced < 0 and len(active) > 1)
                ):
                    self.actor = i
                    return
            if self.street == 3:
                break
            self.street += 1
            self.burn.append(self.deck.pop())
            self.board.extend(
                self.deck.pop() for _ in range(3 if self.street == 1 else 1)
            )
            self.nbet = self.top = 0
            self.inc = self.big
            for s in self.seats:
                s.bet = 0
                s.faced = -1
                if not s.folded and s.chips:
                    s.action = ""
            after = self.dealer
        self.finish()

    def finish(self):
        if self.done:
            raise ValueError("已结算，不能重复派奖")
        self.done = True
        self.actor = None
        seats = self.seats
        live = self.contenders()
        self.show = len(live) > 1
        self.pots = settle(seats, live, self.order(self.dealer), self.board)
        self.validate()

    def view(self, viewer=0):
        public = []
        for i, s in enumerate(self.seats):
            known = i == viewer or (self.show and not s.folded)
            public.append(
                dict(
                    name=s.name,
                    chips=s.chips,
                    bet=s.bet,
                    paid=s.paid,
                    action=s.action,
                    rank=s.rank,
                    folded=s.folded,
                    label=s.label,
                    won=s.won,
                    hole=s.hole.copy() if known else [],
                    playing=bool(s.hole),
                    mode="ai" if s.mode.startswith("ai:") else s.mode,
                )
            )
        return dict(
            hand=self.hand,
            seats=public,
            board=self.board.copy(),
            actor=self.actor,
            pot=sum(s.paid for s in self.seats),
            dealer=self.dealer,
            sb=self.sb,
            bb=self.bb,
            street=self.street,
            small=self.small,
            big=self.big,
            nbet=self.nbet,
            top=self.top,
            stack=self.settings["stack"],
            level=self.level + 1,
            interval=self.settings["interval"],
            done=self.done,
            over=len(self.alive()) == 1,
            pots=[
                dict(amount=p["amount"], winners=p["winners"].copy()) for p in self.pots
            ],
            events=[e.copy() for e in self.events],
            legal=self.legal() if viewer == self.actor else {},
        )
