"""Build an offline report after scripts/check_project.py --level L4.

Only synthetic test data, maintained documentation and the retained policy
evaluation are embedded. Nothing is read from the player database.
"""

import argparse
import base64
import hashlib
import json
import re
from html import escape
from pathlib import Path
from string import Template

if __package__:
    from .check_scope import select
    from .release_files import version
else:
    from check_scope import select
    from release_files import version

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs"
RUN = ROOT / ".review"
REPORT = RUN / f"River-Club-v{version()}.html"
SCENES = [
    ("river-1280", "河牌行动", "同一牌桌中的淘汰、弃牌和公共牌悬停。"),
    ("main-menu", "主菜单", "比赛、存档、玩家档案与设置的入口。"),
    ("current-加载存档", "加载存档", "同一场比赛的手动与自动保存共用一份存档。"),
    ("save-options", "自动保存", "调整结算后的保存间隔，或关闭自动保存。"),
    ("saved-result", "查看结果", "完赛存档只读展示名次，不重新结算。"),
    (
        "settings-game",
        "新游戏",
        "骰子直接抽取本地难度与风格，大模型席位须单独指定。",
    ),
    ("stress-8-1280", "八人牌桌", "在有限空间内检查长金额、三个底池和加注面板。"),
    ("confirm-all-in", "全下确认", "原位显示投入金额，再点同一按钮才会全下。"),
    ("seat-info", "电脑详情", "主动查看后显示本场难度和风格。"),
    ("royal-8-1280", "七个底池", "八人平分主池和六个边池。"),
    ("flop-equity", "提前摊牌", "权益计算只使用当时已公开的牌和可参与的底池。"),
    ("deck-classic", "经典红黑", "数字牌、角标和镜像人物牌。"),
    ("deck-four", "四色牌", "黑桃、红心、梅花与方块各有独立颜色。"),
    ("career1280", "生涯总览", "档案中的数据来自合成牌局。"),
    ("heatmap1280", "起手牌", "胜率按整手净盈利次数除以实际参与手数计算。"),
    (
        "omniscient1280",
        "收藏复盘",
        "全知视角显示已发底牌，策略参考只使用玩家当时已知的信息。",
    ),
    ("fast-final", "最终排名", "玩家出局后快速结算，最后一手也可以收藏。"),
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
    if not raw.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError(f"Invalid screenshot: {path.name}")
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
        "v2 与 v1 同桌 · 2 人",
        "v2 与 v1 同桌 · 6 人",
        "v2 与 v1 同桌 · 8 人",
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


def interaction_rows(probe):
    labels = {
        "settings": "设置分页",
        "profile": "档案分页",
        "toggle": "效果开关",
        "select": "下拉选择",
        "slider": "音量滑块",
        "list": "存档悬停",
    }
    rows = []
    for key, label in labels.items():
        timing = probe["median_p95"][key]
        cells = []
        for field in ("queue", "dom", "frame", "settled", "ack"):
            value = "—"
            if field in timing:
                median, p95 = timing[field]
                value = f"{median:.2f} / {p95:.2f}"
            cells.append(f"<td>{value}</td>")
        rows.append(f'<tr><th scope="row">{label}</th>{"".join(cells)}</tr>')
    return "\n".join(rows)


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def build(qa, output):
    test = read(qa.parent / "checks.json")
    expected = select([], "L4")
    if (
        test.get("version") != version()
        or test.get("level") != expected.level
        or not test.get("audit")
        or sorted(test.get("suites_passed", [])) != sorted(expected.suites)
        or test.get("stability") not in ("short", "targeted")
    ):
        raise ValueError(
            "Run scripts/check_project.py --level L4 for this version first"
        )
    data = (qa / "endurance.json").read_bytes()
    endurance = json.loads(data)
    if (
        hashlib.sha256(data).hexdigest() != test.get("endurance_sha256")
        or endurance.get("profile") != test["stability"]
        or endurance.get("passed") is not True
    ):
        raise ValueError("Missing or mismatched stability evidence for --level L4")
    rules = read(qa.parent / "audit.json")["rules"]
    arena = read(ROOT / "training/reports/arena.json")
    perf = read(qa / "bench.json")
    probe = read(qa / "current.json")
    last = endurance["observations"][-1]
    tabs, figures = gallery(qa)
    tpl = Template(
        Path(__file__).with_name("release_report.html").read_text(encoding="utf8")
    )
    output.write_text(
        tpl.substitute(
            version=version(),
            tests=f"{test['pytest']['v2']:d}",
            legacy=f"{test['pytest']['v1']:d}",
            suites=len(test["suites_passed"]),
            duration=f"{test['seconds'] / 60:.1f}",
            timing="并行检查中最长一组" if test.get("commit") else "完整检查",
            cycles=last["cycles"],
            games=f"{arena['games']:,d}",
            seeds=f"{arena['seeds']:d}",
            tournaments=f"{rules['tournament']:,d}",
            snapshots=f"{rules['snapshot']:,d}",
            fps=f"{perf['complex']['fps']:.2f}",
            width=f"{perf['size'][0]:d}",
            height=f"{perf['size'][1]:d}",
            hands=f"{last['hands']:d}",
            minutes=f"{last['seconds'] / 60:.1f}",
            samples=f"{probe['samples']:d}",
            writes=f"{probe['drag_writes']:d}",
            edge=escape(probe["browser"]),
            interactions=interaction_rows(probe),
            architecture=render(DOC / "架构与兼容.md", "system"),
            stats=render(DOC / "统计口径.md", "stats"),
            strategy=render(DOC / "STRATEGY.md", "strategy"),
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
        default=RUN / "qa",
        help="QA directory next to checks.json and audit.json",
    )
    ap.add_argument("--output", type=Path, default=REPORT)
    args = ap.parse_args()
    try:
        build(args.qa, args.output)
    except FileNotFoundError as exc:
        ap.error(
            f"Missing input {exc.filename}. Run scripts/check_project.py --level L4 first."
        )
    print("Offline report", args.output)
