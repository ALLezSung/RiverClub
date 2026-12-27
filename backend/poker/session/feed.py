"""One public timeline per local table. A cue never changes poker state."""

from copy import deepcopy

from ..agents.equity import revealed_equity
from ..engine.public import table_view
from .events import action_cues, opening, settlement


class HandFeed:
    def __init__(self):
        self.reveal = None
        self.equity = None
        self.records = None
        self.wait = 0.0
        self.lead_in = 0.0

    def view(self, g):
        public = table_view(g, self.reveal)
        if self.reveal is not None:
            public["equity"] = self.equity
        return public

    def commit(self, g, before, records, fast):
        self.lead_in = 0.0
        if fast:
            return []
        cues = opening(g) if before is None else action_cues(g, before)
        if not g.done:
            if g.actor == 0:
                cues.append(dict(kind="turn"))
            elif before is None:
                # Finish the deal before a bot starts thinking. Model deadlines
                # and regular 1–3 second pauses use elapsed real time thereafter.
                self.lead_in = 1.24 + 0.148 * len(g.alive()) + 0.30 * (g.hand > 1)
            elif g.street > before.street:
                self.lead_in = 1.25 if g.street == 1 else 1.0
            return cues
        if g.show and g.events[-1][0] < 3:
            self.reveal = g.events[-1][0]
            self.equity = revealed_equity(table_view(g, self.reveal))
            self.records = deepcopy(records)
            cues.append(dict(kind="open"))
            self.wait = 1.9 if before else 4.6
        else:
            cues.extend(settlement(g))
        return cues

    def step(self, g, skip=False):
        if self.reveal is None:
            raise ValueError("当前没有待揭晓的公共牌")
        if skip or self.reveal == 3:
            self.reveal = self.equity = self.records = None
            self.wait = 0.0
            return [] if skip else settlement(g, already_open=True)
        self.reveal += 1
        self.equity = revealed_equity(table_view(g, self.reveal))
        self.wait = 1.35 if self.reveal == 3 else 1.9
        return [dict(kind="street", street=self.reveal)]
