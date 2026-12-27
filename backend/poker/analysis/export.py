"""Human-readable CSV of aggregates only. No archive, DB keys or free text."""

import csv
import io

from .behavior import SIZES


def export_csv(book):
    out = io.StringIO(newline="")
    rows = csv.writer(out)
    t = book["totals"]
    rows.writerow(
        [
            "生涯总览",
            "参赛",
            "完赛",
            "参与手数",
            "冠军",
            "平均排名",
            "累计 BB",
            "最佳摊牌牌型",
        ]
    )
    rows.writerow(
        [
            "总计",
            t["entries"],
            t["finished"],
            t["hands"],
            t["wins"],
            t["ranks"] / t["finished"] if t["finished"] else "",
            t["bb"],
            t["best"],
        ]
    )
    rows.writerow(["单手极值", "净筹码", "BB"])
    for key, label in (("profit", "最大净盈利"), ("loss", "最大净亏损")):
        rows.writerow([label, *(t[key] or ["", ""])])
    rows.writerow(["指标", "分子或总额", "分母", "比率或平均值"])
    for k, (hit, n) in book["metrics"].items():
        rows.writerow([k, hit, n, hit / n if n else ""])
    rows.writerow(["下注尺度", *SIZES])
    for st, counts in zip(("翻前", "翻牌", "转牌", "河牌"), book["sizes"], strict=True):
        rows.writerow([st, *counts])
    rows.writerow(
        ["分组", "类别", "手数", "主动入池", "翻前加注", "净盈利手数", "净 BB"]
    )
    for group, label in [
        ("by_position", "位置"),
        ("by_depth", "有效筹码"),
        ("by_size", "人数"),
        ("cards", "起手牌类别"),
        ("category", "起手牌类型"),
        ("made", "摊牌牌型"),
    ]:
        for key, row in book[group].items():
            rows.writerow(
                [
                    label,
                    key,
                    row["n"],
                    row["vpip"],
                    row["pfr"],
                    row["wins"],
                    row["bb"],
                ]
            )
    return out.getvalue().encode("utf-8-sig")
