"""Create an offline reading copy of the Markdown verification reports.

The Markdown files and training/reports remain authoritative. Only named,
synthetic Edge fixtures are embedded. No private database is opened.
"""

import argparse
import base64
import json
import re
from html import escape
from pathlib import Path
from string import Template

if __package__:
    from .release_files import version
else:
    from release_files import version

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs"
RUN = DOC / "measurements/experience"
REPORT = DOC / f"River-Club-v{version()}.html"
CHECKS = DOC / "measurements" / f"checks-v{version()}.json"
SCENES = [
    (
        "river-1280",
        "河牌行动",
        "两手真实规则对局。Ivy 上一手出局，Ace 与 Moss 本手弃牌。悬停黑桃 Q 可放大牌面。",
    ),
    (
        "stress-8-1280",
        "八人牌桌",
        "1280 × 720 · 长金额、三池、加注面板和四色牌。为检查排版而构造的拥挤局面。",
    ),
    ("royal-8-1280", "七个底池", "八人平分主池和六个边池，每个池都保留筹码和数字。"),
    ("main-menu", "主菜单", "本地新游戏、存档、玩家档案和游戏设置。"),
    (
        "deck-classic",
        "经典红黑",
        "52 张牌共用一套原创点数字形。注意双字符 10、镜像角标和 12 幅人物。",
    ),
    ("deck-four", "四色牌", "同一副牌切换为深蓝黑桃、红心、深绿梅花与橙色方块。"),
    ("settings-game", "游戏设置", "每场开始才确定随机的难度和风格，AI 须显式选择。"),
    ("flop-equity", "提前摊牌", "权益只使用此刻已公开的牌和可参与的底池。"),
    (
        "royal-celebration",
        "多池派奖",
        "刻意构造的皇家同花顺公牌，八人分配七个底池，检验多次平分。",
    ),
    ("career1280", "生涯总览", "测试库中的累计结果，不含任何真实玩家数据。"),
    (
        "heatmap1280",
        "起手牌",
        "四种视图保持选中同一手牌。图中 JJ 共参与 4 手，其中 1 手净盈利，每手牌胜率为 25%。",
    ),
    (
        "omniscient1280",
        "收藏复盘",
        "主动选择全知视角后能看到已发底牌。策略参考仍只用玩家在当时已知的信息。",
    ),
    ("fast-final", "最终排名", "玩家出局后切换快速结算。最后一手也可以单独收藏。"),
]


def inline(line):
    # This renderer intentionally accepts only the project's Markdown subset.
    html = escape(line)
    html = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"<strong>\1</strong>", html)
    html = re.sub(r"`([^`]+)`", r"<code>\1</code>", html)
    return re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", html)


def render(path, part):
    out = []
    lines = path.read_text(encoding="utf8").splitlines()
    i = 0
    section = 0
    while i < len(lines):
        line = lines[i].strip()
        i += 1
        if not line or line.startswith("# "):
            continue
        if line.startswith("##"):
            section += 1
            level = 4 if line.startswith("###") else 3
            out.append(
                f'<h{level} id="{part}-{section}">'
                + inline(line.lstrip("# "))
                + f"</h{level}>"
            )
        elif line.startswith("|"):
            rows = [line]
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(lines[i].strip())
                i += 1
            out.append('<div class="scroll" tabindex="0"><table>')
            for j, row in enumerate(rows):
                if j == 1:
                    continue
                field = "th" if j == 0 else "td"
                columns = [inline(v.strip()) for v in row.strip("|").split("|")]
                out.append(
                    ("<thead>" if not j else "")
                    + "<tr>"
                    + "".join(f"<{field}>{v}</{field}>" for v in columns)
                    + "</tr>"
                    + ("</thead><tbody>" if not j else "")
                )
            out.append("</tbody></table></div>")
        elif line.startswith(("~~~", "```")):
            block = []
            while i < len(lines) and not lines[i].startswith(line[:3]):
                block.append(lines[i])
                i += 1
            i += 1
            out.append("<pre>" + escape("\n".join(block)) + "</pre>")
        else:
            out.append("<p>" + inline(line.removeprefix("- ")) + "</p>")
    return "\n".join(out)


def screenshot(path):
    raw = path.read_bytes()
    assert raw.startswith(b"\x89PNG")
    return "data:image/png;base64," + base64.b64encode(raw).decode("ascii")


def gallery(qa):
    controls = []
    scenes = []
    for idx, (key, label, note) in enumerate(SCENES):
        data = screenshot(qa / (key + ".png"))
        controls.append(
            f'<button type="button" data-index="{idx}" aria-pressed="{str(idx == 0).lower()}">{label}</button>'
        )
        hidden = " hidden" if idx else ""
        scenes.append(
            f'<figure{hidden}><img width="1280" alt="{label}" src="{data}"><figcaption>{note}</figcaption></figure>'
        )
    return "\n".join(controls), "\n".join(scenes)


def forest(arena):
    # One scale and zero line for all paired mean-rank differences.
    labels = [
        "新旧同桌 · 2 人",
        "新旧同桌 · 6 人",
        "新旧同桌 · 8 人",
        "随机合法",
        "被动跟注",
        "极紧",
        "固定进攻",
        "旧版困难",
    ]
    keys = ["C_2", "C_6", "C_8", "B_random", "B_passive", "B_nit", "B_pressure", "B_v1"]
    values = [arena["paired"][k]["rank"] for k in keys]
    lo = min(-1.4, *[r["low"] - 0.01 for r in values])
    hi = max(0.2, *[r["high"] + 0.01 for r in values])

    def x(number):
        return 100 * (number - lo) / (hi - lo)

    rows = [f'<div class="plot" style="--zero:{x(0):.4f}%">']
    for name, r in zip(labels, values, strict=True):
        a, b = x(r["low"]), x(r["high"])
        mode = (
            "unclear"
            if r["low"] <= 0 <= r["high"]
            else "positive"
            if r["high"] < 0
            else "negative"
        )
        rows.append(
            f'<div class="pair {mode}"><span>{name}</span>'
            f'<div aria-hidden="true" class="scale"><i style="left:{a:.3f}%;width:{b - a:.3f}%"></i>'
            f'<b style="left:{x(r["mean"]):.3f}%"></b></div>'
            f"<code>{r['mean']:+.3f}　[{r['low']:+.3f}, {r['high']:+.3f}]</code></div>"
        )
    rows.append(
        f'<div class="pair ticks"><span>名次差</span><div class="scale"><small>{lo:.1f}</small><small>0</small><small>+{hi:.1f}</small></div><span>均值与约 95% 区间</span></div></div>'
    )
    return "\n".join(rows)


def build(qa, output):
    reports = ROOT / "training/reports"
    arena = json.loads((reports / "arena.json").read_text(encoding="utf-8"))
    runs = json.loads((RUN / "edge-runs.json").read_text(encoding="utf-8"))
    perf = runs["runs"][runs["representative"]]
    stability = json.loads((RUN / "endurance.json").read_text(encoding="utf-8"))
    test = json.loads(CHECKS.read_text(encoding="utf-8"))
    if test["version"] != version():
        raise ValueError("Verification results are for a different game version")
    tabs, figures = gallery(qa)
    tpl = Template(
        Path(__file__).with_name("release_report.html").read_text(encoding="utf8")
    )
    output.write_text(
        tpl.substitute(
            version=version(),
            tests=test["pytest"]["v2"],
            games=f"{arena['games']:,}",
            fps=f"{perf['complex']['fps']:.2f}",
            hands=stability["observations"][-1]["hands"],
            seeds=arena["seeds"],
            audit=render(DOC / "代码审查.md", "audit"),
            prototypes=screenshot(RUN / "prototypes.png"),
            experience=render(DOC / "体验优化.md", "experience"),
            release_checks=render(DOC / f"验收-v{version()}.md", "release"),
            sections=render(DOC / "验收记录.md", "check"),
            strategy=render(ROOT / "STRATEGY.md", "strategy"),
            media=render(DOC / "资源.md", "assets"),
            tabs=tabs,
            figures=figures,
            forest=forest(arena),
        ),
        encoding="utf8",
        newline="\n",
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "qa",
        type=Path,
        nargs="?",
        default=ROOT / ".review/qa",
        help="directory containing Edge QA screenshots",
    )
    ap.add_argument("--output", type=Path, default=REPORT)
    args = ap.parse_args()
    build(args.qa, args.output)
