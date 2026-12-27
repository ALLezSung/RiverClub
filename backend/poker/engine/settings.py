"""Shared constraints for new games and restored tournaments."""

BET_CAP = 5
LOCAL_MODES = ("easy", "normal", "hard")


STYLES = (
    "balanced",
    "nit",
    "tag",
    "lag",
    "tight_passive",
    "loose_passive",
    "station",
    "maniac",
)


def initial_settings():
    return dict(
        small=100, stack=20_000, interval=20, bots=["normal"] * 5, styles=["random"] * 5
    )


def checked_settings(raw, *, preferences=False):
    if not isinstance(raw, dict) or set(raw) - {"styles"} != {
        "small",
        "stack",
        "interval",
        "bots",
    }:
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
            mode in LOCAL_MODES
            or (preferences and mode == "random")
            or mode.startswith("ai:")
            and mode[3:].strip()
        ):
            raise ValueError("请检查玩家难度")
    # Only old settings lack the key. New games from the UI request random.
    styles = raw.get("styles", ["balanced"] * len(bots))
    if (
        not isinstance(styles, list)
        or len(styles) != len(bots)
        or not all(s in STYLES or (preferences and s == "random") for s in styles)
    ):
        raise ValueError("请检查打法风格")
    return {**raw, "bots": bots.copy(), "styles": styles.copy()}


def draw_settings(raw, choice):
    checked = checked_settings(raw, preferences=True)
    for field, options in [("bots", LOCAL_MODES), ("styles", STYLES)]:
        checked[field] = [
            choice(options) if v == "random" else v for v in checked[field]
        ]
    return checked
