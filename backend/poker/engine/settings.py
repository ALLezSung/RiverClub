"""Shared constraints for new games and restored tournaments."""

BET_CAP = 5
LOCAL_MODES = ("easy", "normal", "hard")


def checked_settings(raw):
    if not isinstance(raw, dict) or set(raw) != {"small", "stack", "interval", "bots"}:
        raise ValueError("请检查比赛设置")
    small, stack, interval, bots = (
        raw["small"],
        raw["stack"],
        raw["interval"],
        raw["bots"],
    )
    if not (
        all(type(x) is int for x in (small, stack, interval))
        and 1 <= small <= 1_000_000
        and 2 <= stack <= 100_000_000
        and 0 <= interval <= 10_000
    ):
        raise ValueError("请检查盲注、筹码和升盲间隔")
    if stack < 2 * small:
        raise ValueError("初始筹码不能少于大盲")
    if not isinstance(bots, list) or not 1 <= len(bots) <= 7:
        raise ValueError("比赛需要 2 到 8 名玩家")
    for mode in bots:
        if not isinstance(mode, str) or not (
            mode in LOCAL_MODES or mode.startswith("ai:") and mode[3:].strip()
        ):
            raise ValueError("请检查玩家难度")
    return {**raw, "bots": bots.copy()}
