"""Opportunity counters. All definitions and examples live in docs/统计口径.md."""

from dataclasses import dataclass, field

PREFLOP = {
    "VPIP": "主动投入筹码的手数 / 参与手数（含补小盲）",
    "PFR": "翻前加注手数 / 参与手数（含短码加注）",
    "3-Bet": "完整第三注 / 有权且足额再加注的机会",
    "4-Bet": "完整第四注 / 有权且足额再加注的机会",
    "Fold to 3-Bet": "开池后面对第三注弃牌 / 直接面对第三注的机会",
    "Limp": "未加注时主动跟入 / 未加注且需要补注的机会",
    "RFI": "率先入池并加注 / 前面全弃且能加注的机会",
    "ATS": "后位率先加注 / 前面全弃至 CO、BTN 或 SB 且能加注的机会",
    "大盲防守": "大盲首次面对加注时继续 / 首次需要补注的机会",
}
POSTFLOP = {
    "C-Bet": "翻前最后加注者在翻牌率先下注 / 该玩家可领先下注的首次机会",
    "Fold to C-Bet": "面对翻牌延续下注弃牌 / 直接面对该注的机会",
    "Check-Raise": "过牌后加注 / 过牌后首次面对下注且有加注权的机会",
    "AF": "翻后下注与加注次数 / 跟注次数",
    "Agg%": "翻后下注与加注 / 除过牌之外的翻后操作",
    "Donk Bet": "向上一街进攻者领先下注 / 该玩家仍可行动且尚未行动时的机会",
    "WTSD": "参与摊牌 / 看到翻牌的手数",
    "W$SD": "摊牌且净盈利 / 参与摊牌的手数",
    "WWSF": "看到翻牌后净盈利 / 看到翻牌的手数",
}
SIZING = {
    "All-in": "主动全下（含跟到全下） / 可以全下的操作",
    "面对全下跟注": "跟注 / 面对尚未被再加注的主动全下",
    "开池尺度": "翻前完整开池目标总额之和（BB） / 次数",
    "3-Bet 尺度": "完整第三注目标总额之和（BB） / 次数",
}
METRICS = PREFLOP | POSTFLOP | SIZING
SECTIONS = (list(PREFLOP), list(POSTFLOP), list(SIZING))
SIZES = ("小注", "半池", "满池", "超池")


def mark(stats, key, hit, opportunity=True):
    if opportunity:
        stats[key][0] += int(hit)
        stats[key][1] += 1


def preflop(stats, actions, hero, position, big, bb):
    entered = raised = vpip = pfr = False
    first = True
    opener = None
    faces_three = False
    last = None
    for d in actions:
        if d.street:
            break
        if d.actor == hero:
            vpip |= d.paid > 0
            pfr |= d.attack
            if not entered and d.may_raise:
                mark(stats, "RFI", d.attack)
                mark(stats, "ATS", d.attack, position in ("BTN", "HU-BTN", "SB", "CO"))
            mark(stats, "Limp", d.flat, not raised and d.legal["fold"])
            mark(
                stats,
                "大盲防守",
                d.move != "Fold",
                first and hero == bb and d.legal["fold"],
            )
            mark(
                stats,
                "Fold to 3-Bet",
                d.move == "Fold",
                faces_three and d.legal["fold"],
            )
            faces_three = False
            if d.number in (2, 3) and d.legal["minimum"] is not None:
                mark(stats, f"{d.number + 1}-Bet", d.full)
            if d.full and d.number in (1, 2):
                amount = stats["开池尺度" if d.number == 1 else "3-Bet 尺度"]
                amount[0] += d.target / big
                amount[1] += 1
            first = False
        entered |= d.paid > 0
        if d.attack:
            raised = True
            last = d.actor
            # A third bet creates a single direct response. An intervening
            # short raise changes the price even though the cap is unchanged.
            faces_three = opener == hero and d.number == 2 and d.full
            if d.number == 1 and d.full:
                opener = d.actor
    mark(stats, "VPIP", vpip)
    mark(stats, "PFR", pfr)
    return vpip, pfr, last


@dataclass
class Street:
    number: int
    previous: int | None
    seen: set = field(default_factory=set)
    last: int | None = None
    cbet: bool = False
    checked: bool = False

    def observe(self, d, hero, stats):
        first = d.actor not in self.seen
        can_lead = first and d.top == 0 and d.may_raise
        continuation = can_lead and self.number == 1 and self.previous == d.actor
        if d.actor == hero:
            mark(stats, "C-Bet", d.attack, continuation)
            donk = (
                can_lead
                and self.previous != hero
                and self.previous in d.able
                and self.previous not in self.seen
            )
            mark(stats, "Donk Bet", d.attack, donk)
            mark(
                stats, "Fold to C-Bet", d.move == "Fold", self.cbet and d.legal["fold"]
            )
            mark(
                stats,
                "Check-Raise",
                d.attack,
                self.checked and d.legal["fold"] and d.may_raise,
            )
            self.checked = d.move == "Check"
            stats["AF"][0] += int(d.attack)
            stats["AF"][1] += int(d.flat)
            mark(stats, "Agg%", d.attack, d.move != "Check")
        if d.attack:
            self.cbet = continuation
            self.last = d.actor
        self.seen.add(d.actor)


def update(stats, sizes, actions, hero, position, big, bb):
    vpip, pfr, last = preflop(stats, actions, hero, position, big, bb)
    current = Street(1, last)
    for d in actions:
        if d.street:
            if current.number != d.street:
                current = Street(d.street, current.last)
            current.observe(d, hero, stats)
        if d.actor != hero:
            continue
        mark(stats, "All-in", d.move == "All in", d.legal["allin"])
        mark(stats, "面对全下跟注", d.flat, d.against_shove)
        if d.attack:
            add = d.paid - d.legal["call"]
            pot = d.pot + d.legal["call"]
            bucket = (
                0
                if add * 5 < pot * 2
                else 1
                if add * 4 < pot * 3
                else 2
                if add <= pot
                else 3
            )
            sizes[d.street][bucket] += 1
    return vpip, pfr
