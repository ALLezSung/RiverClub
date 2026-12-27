"""Describe actual preflop choices separately from the all-hands VPIP and PFR."""


def observe_choice(book, first, size, position, depth):
    # Older books have no way to identify walks and forced all-ins. Never
    # infer those opportunities from the number of hands dealt.
    choices = book.setdefault(
        "choices", {"n": 0, "entries": 0, "expected": 0, "can_raise": 0, "raises": 0}
    )
    # Sum percentage points as integers to keep the threshold exact.
    expected = 56 if size == 2 else 36 if size <= 4 else 25
    if position in ("BTN", "CO", "SB", "HU-BTN"):
        expected += 7
    elif position in ("UTG", "UTG+1"):
        expected -= 5
    if depth in ("≤10", "10–20"):
        expected += 4
    choices["n"] += 1
    choices["expected"] += expected
    choices["entries"] += int(first.paid > 0)
    if first.paid and first.may_raise:
        choices["can_raise"] += 1
        choices["raises"] += int(first.attack)


def portrait(book):
    if not book["totals"]["hands"]:
        return "第一次结算后，这里会显示你的入池习惯、位置选择和筹码深度。"

    def common(k):
        return max(book[k], key=lambda key: book[k][key]["n"])

    size, pos, depth = map(common, ["by_size", "by_position", "by_depth"])
    intro = f"你最常打 {size} 人桌，常见位置是 {pos}，有效筹码多在 {depth} BB。"
    choices = book.get("choices")
    if not choices or choices["n"] < 24:
        return intro + "目前先记录具体行动，暂不判断打法倾向。"
    delta = choices["entries"] * 100 - choices["expected"]
    margin = 8 * choices["n"]
    tendency = (
        "挑选起手牌比较谨慎"
        if delta < -margin
        else "愿意用更宽的范围入池"
        if delta > margin
        else "入池选择较为适中"
    )
    description = intro + f"结合这些牌局，你{tendency}。"
    if choices["can_raise"] < 10:
        return description
    raises = choices["raises"] * 100
    aggression = (
        "入池时常主动加注"
        if raises > choices["can_raise"] * 64
        else "更多选择先跟注"
        if raises < choices["can_raise"] * 36
        else "跟注与加注都有使用"
    )
    return description + aggression + "。"
