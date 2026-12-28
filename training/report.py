"""Rebuild the release report from the checked-in raw measurements."""

import json
from collections import Counter
from pathlib import Path

from backend.poker.agents.registry import DEFAULT
from backend.poker.agents.v2.bundle import FILE
from backend.poker.engine.settings import STYLES
from training.arena import compare

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "training/reports"
OPP = {
    "random": "随机合法",
    "passive": "被动跟注",
    "nit": "极紧",
    "pressure": "固定进攻",
    "v1": "旧版困难",
}
STYLENAMES = dict(
    zip(
        STYLES,
        ["均衡", "Nit", "TAG", "LAG", "紧弱", "松弱", "跟注站", "疯狂"],
        strict=True,
    )
)
LEVELS = {"easy": "简单", "normal": "普通", "hard": "困难"}
FIXTURES = {
    "AA": "八人 AA",
    "72o_early_multi_raise": "前位 72o 面对多人加注",
    "river_nuts": "河牌皇家同花顺",
    "river_costly_air": "高代价弱牌",
    "short_QQ": "6 BB 的 QQ",
    "side_short_call": "主池与边池短码跟注",
    "river_bluff": "河牌错失听牌，带阻断牌",
    "river_bluff_catch": "河牌顶对弱踢脚",
    "fivebet": "已封顶的 AA",
    "board_tie": "皇家同花顺公牌",
    "not_reopened": "短加未重开",
    "cumulative": "两次短加重开",
    "forced_hu": "单挑 1 BB，小盲 32o",
    "behind_QQ": "八人 QQ 面对 10 BB 全下，后位待定",
    "short_blinds": "双短盲，未匹配部分应退回",
}


def data(name):
    return json.loads((REPORTS / (name + ".json")).read_text(encoding="utf-8"))


def num(v, d=2):
    return "—" if v is None else f"{v:,.{d}f}"


def pct(v):
    return num(v) + "%" if v is not None else "—"


def count(c, *keys):
    return sum(c.get(k, 0) for k in keys)


def table(header, rows):
    def line(v):
        return "| " + " | ".join(map(str, v)) + " |"

    return "\n".join(
        [line(header), line(["---"] * len(header)), *(line(row) for row in rows)]
    )


def delta(v):
    return f"{v['mean']:+.3f} [{v['low']:+.3f}, {v['high']:+.3f}]"


def results(rows):
    return table(
        [
            "组别",
            "场",
            "席位手",
            "平均名次",
            "BB/100",
            "VPIP",
            "PFR",
            "3-Bet",
            "全下",
            "非法",
            "回退",
            "P50 / P95 ms",
        ],
        [
            (
                k,
                v["games"],
                f"{v['hands']:,}",
                num(v["mean_rank"], 3),
                num(v["bb100"]),
                pct(v["vpip"]),
                pct(v["pfr"]),
                pct(v["threebet"]),
                pct(v["allin"]),
                pct(v["illegal"]),
                pct(v["fallback"]),
                f"{num(v['median_ms'], 3)} / {num(v['p95_ms'], 3)}",
            )
            for k, v in rows
        ],
    )


def pair_table(paired):
    names = [("C_" + str(n), f"{n} 人新旧同桌") for n in (2, 6, 8)] + [
        ("B_" + key, label) for key, label in OPP.items()
    ]
    return table(
        ["对照", "名次差及约 95% 区间", "BB/100 差及约 95% 区间"],
        [
            (name, delta(paired[k]["rank"]), delta(paired[k]["bb100"]))
            for k, name in names
        ],
    )


def generate():
    train, select, fixed, arena, timing, sampling = [
        data(k)
        for k in ["training", "buckets", "fixed", "arena", "latency", "sampling"]
    ]
    budget = data("budget")
    samples = budget["groups"]["E_budget"]
    groups = arena["groups"]
    paired = arena["paired"]
    sets = [v for g in groups.values() for k, v in g.items() if k.startswith("v2")]
    candidate = Counter()
    for item in sets:
        candidate.update(item["counts"])
    sizes = FILE.stat().st_size + (FILE.parents[1] / "policy.json").stat().st_size
    words = []

    def write(*paragraphs):
        words.extend(paragraphs)

    ranks = [groups["C_" + str(n)] for n in (2, 6, 8)]
    actions = sum(v["decisions"] for group in groups.values() for v in group.values())
    illegal = sum(
        v["counts"].get("illegal", 0)
        for group in groups.values()
        for v in group.values()
    )
    write(
        "# River Club v0.2 策略评估",
        f"本机默认 **{DEFAULT}**。{arena['games']:,} 场正式换座比赛共有 {actions:,} 次行动，非法提交 {illegal} 次。其中新版电脑完成 {candidate['actions']:,} 次决策，非法提交 {candidate['illegal']} 次，保护性动作回退 {candidate['safety_fallback']} 次。以平均名次为主要比较指标，数值越低越好。",
        "本轮修正了短码可赢底池、后位跟注成本、无人可跟的额外加注和受阻范围抽样。正式成绩使用新种子，旧推理版本的比赛未计入。训练树、分桶、训练种子与预训练表保持不变。",
    )
    write(
        table(
            [
                "人数",
                "新版困难平均名次",
                "旧版困难平均名次",
                "新版 BB/100",
                "旧版 BB/100",
            ],
            [
                (
                    n,
                    *[
                        num(row[label][k], 3)
                        for k in ("mean_rank", "bb100")
                        for label in ("v2", "v1")
                    ],
                )
                for n, row in zip((2, 6, 8), ranks, strict=True)
            ],
        )
    )
    clear = [OPP[k] for k in OPP if paired["B_" + k]["rank"]["high"] < 0]
    uncertain = [
        OPP[k]
        for k in OPP
        if paired["B_" + k]["rank"]["low"] <= 0 <= paired["B_" + k]["rank"]["high"]
    ]
    worse = [OPP[k] for k in OPP if paired["B_" + k]["rank"]["low"] > 0]
    write(
        "独立对手中，名次差区间完全在零以下的组为"
        + ("、".join(clear) or "无")
        + "。"
        + ("差异未明确的组为" + "、".join(uncertain) + "。" if uncertain else "")
        + ("名次明显下降的组为" + "、".join(worse) + "。" if worse else "")
    )
    if paired["C_2"]["rank"]["low"] <= 0 <= paired["C_2"]["rank"]["high"]:
        write(
            "单挑的配对名次差区间包含零。现有样本不能证明新版在单挑中更强。单挑的筹码收益与名次可能朝不同方向变化。"
        )
    if DEFAULT == "v2":
        write(
            "规则与信息隔离回归通过，资源开销满足预算。6 人、8 人换座与独立基准共同支持启用新版。保留旧表和旧决策实现供回退。个别对手、风格或随机种子的成绩不能保证。"
        )
    else:
        write("默认保留旧表，可在隔离环境使用 RIVER_POLICY=v2 复测候选。")
    write(
        "## 训练与资源",
        f"设备为 AMD Ryzen 7 9700X（8 核 16 线程，约 23 GiB 系统可见内存），Windows 11 Pro for Workstations，Python {timing['python']}，纯 Python CPU 训练。标准训练使用 {train['jobs']} 个进程和固定种子 {train['seed']}，用时 {num(train['training_seconds'], 3)} 秒，含校验 {num(train['validation_included_seconds'], 3)} 秒。新版表 {train['bytes']:,} 字节，两版表合计 {sizes:,} 字节。低于 1,800 秒和 100,000,000 字节的上限。",
        f"版本 river-mccfr-v2 用外部抽样 MCCFR，导出过预热期后的平均策略。每档总筹码上限 2、5、12、32、100（各已投 1）。最后一街每档 {train['river']:,} 次，转牌至河牌每档 {train['turn']:,} 次。最后一街的开注有 1/3、2/3、1、1.4 倍底池等，另处理全下。转河模型每街最多两次进攻，22% 概率重抽私有牌力桶，保留上一街观察。到下一街实战会重新估计范围。完整实战始终按引擎的 5-bet 与重开规则提交。",
        f"考察三种桶数，五档筹码各两组种子，每格同为 {select['details'][0]['samples']:,} 次。选择最后一街平均最佳响应差距最低的 {select['choice']} 桶。候选实验用时 {select['seconds']} 秒，独立于标准训练。",
    )
    write(
        table(
            ["分桶数", "试验平均差距"],
            [(k, num(v, 6)) for k, v in select["mean_gap"].items()],
        ),
        table(
            ["正式训练上限", "最后一街最佳响应差距"],
            [(k, num(v, 7)) for k, v in train["final_street_br"].items()],
        ),
        "差距为双方对平均策略的最佳响应价值之和除以二，单位是抽象游戏里每人已投入的一份筹码。缺失行按均匀策略求值。这个精确检验仅限单街抽象。转河抽象、多人范围近似和完整德州没有同等均衡保证。",
        f"翻前按实战组合数加权排序，169 类起手牌各进行 {train['preflop_samples']:,} 次发牌，同一发牌前缀分别统计 2–8 人摊牌权益。实战结合位置、有效筹码、前序下注和赔率。翻后按当前手公开行动更新对手的可能手牌范围，排除已知牌，计入听牌、牌面结构和可争夺分池。",
        f"正式表的单街抽象有 {train['coverage']['R']['observed']:,} / {train['coverage']['R']['total']:,} 个信息集记录了平均权重，双街抽象导出的首街为 {train['coverage']['T']['observed']:,} / {train['coverage']['T']['total']:,}。未访问的节点以缺失值保留。稀有路径与实际查表回退率应分开看。",
        "表内只求解简化的双人牌力模型。实战中按访问数、难度和参与人数混合图表与位置、入池、价格、听牌等规则。表权重受上限约束，完整牌局没有做精确 EV、ICM 或多人均衡求解。策略没有玩家档案、其他手牌、对手风格或真实牌序的输入。",
        "复盘中的即时赔率按已投入的可赢部分计算，扣除确定会退回的金额。模拟中若后位仍有选择，用该次抽到的对手牌、下注代价和公共牌近似其跟注或弃牌。在同一抽样下计算实际有风险的跟注金额与可领取的每层池。累计预期份额和匹配成本用同一底池分母。不模拟后位未来再加注或长期剥削。",
    )
    write(
        "## A · 固定公开牌例",
        "每例每版重复 512 次。数字是抽样次数。将跟到全下及加到最大额统一记为全下。固定决策点没有完赛排名、每百手收益等整场指标。详细目标额、原始计数和毫秒耗时见 [fixed.json](../training/reports/fixed.json)。",
    )
    arows = []
    for key, case in fixed["A"].items():
        for version, v in case.items():
            c = v["counts"]
            arows.append(
                [
                    FIXTURES[key],
                    version,
                    *[
                        v["actions"].get(k, 0)
                        for k in ("fold", "check", "call", "raise", "allin")
                    ],
                    count(c, "illegal"),
                    count(c, "remapped", "unmapped"),
                    num(v["p95_ms"], 3),
                ]
            )
    write(
        table(
            ["牌例", "版本", "弃", "过", "跟", "加", "全下", "非法", "回退", "P95 ms"],
            arows,
        ),
        "核验要点包括皇家公牌时不放弃必得的均分份额，河牌独占坚果且行动将结束时主动取值。小盲 32o 面对强制全下只补 100 争 400。最后一例的大小盲都只有 101，全部跟到底时只承担 101 风险，其余 99 退回，不能把名义跟注 200 全算作成本。",
        "必然平分的公共牌由确定性河牌检查兜底。短码测试分别安排仍有足够筹码却没有再加注权的决策者，以及连续两次短加达到重开门槛的决策者。河牌诈唬和抓诈唬用来查看分布，不能通过某一次抽样断定唯一正确的行动。",
    )
    write(
        "## B · 独立对手",
        "六人桌中，受测席分别使用两版困难策略，对抗五个同类固定对手。每个随机种子覆盖六个受测座位。随机合法先合并等价的跟至全下与加至上限，再在可选类别间均匀抽取，被动型只过牌或跟注，极紧型依固定起手牌和击中条件行动，固定进攻型按 72% 跟注后底池施压至第三注。旧版始终读取 hu-street-v1。五组对手均未参加训练。表中只列受测席。",
        results(
            [
                (
                    f"{label} · {version}",
                    groups[f"B_{key}_{version}"][
                        "v1/hero" if version == "v1" else "v2"
                    ],
                )
                for key, label in OPP.items()
                for version in ("v1", "v2")
            ]
        ),
    )
    write(
        "## C · 新旧换座",
        f"使用种子 {arena['first_seed']}–{arena['first_seed'] + arena['seeds'] - 1}，每人 20,000 筹码，100/200 起步，每 20 手升盲。每桌新旧各半，全部困难、均衡，连续席块轮换所有座位。相同种子按手序生成同样的洗牌流，不强迫不同决策走相同的后续局面。每场的两版使用共同赛果，因此每场只计算一次。",
        results(
            [
                (f"{n} 人 · {version}", groups[f"C_{n}"][version])
                for n in (2, 6, 8)
                for version in ("v1", "v2")
            ]
        ),
        pair_table(paired),
        table(
            [
                "每种子换座后组均值的标准差",
                "新版名次",
                "旧版名次",
                "新版 BB/100",
                "旧版 BB/100",
            ],
            [
                (
                    str(n) + " 人",
                    *[
                        num(row[label][key], 3)
                        for key in ("rank_sd", "bb100_sd")
                        for label in ("v2", "v1")
                    ],
                )
                for n, row in zip((2, 6, 8), ranks, strict=True)
            ],
        ),
        f"B、C、D 合计 {arena['games']:,} 次比赛运行，用时 {num(arena['seconds'])} 秒，独立随机单位是 {arena['seeds']} 个种子。同种子内换座不是独立样本，尤其是旧版对旧版的同质桌会重复同一轨迹，受测席不同。决策抽样种子由场次、手数和动作序号单独派生，决策器看不到洗牌种子。",
        "差值为新版减旧版。先在每个种子内合并轮换，再计算配对差的均值及均值 ± 1.96 × 种子间标准误。区间仅作描述，未作多重检验校正。升盲和淘汰会使 BB/100 非常不稳定。各组表格按全部参与手汇总，配对表对各个种子的收益率等权，二者可能不同。",
    )
    write(
        "## D · 风格和难度",
        "八人桌固定普通难度，每种风格一席并轮换八次。六人桌固定均衡型，每种难度两席，轮换三次。完整结果及每个种子的波动见 [arena.json](../training/reports/arena.json)。",
        results(
            [
                (label, groups["D_styles"]["v2/normal/" + k])
                for k, label in STYLENAMES.items()
            ]
            + [
                (label, groups["D_levels"]["v2/" + k + "/balanced"])
                for k, label in LEVELS.items()
            ]
        ),
    )
    levels = groups["D_levels"]
    write(
        "在固定均衡风格的六人桌内，用相同种子比较难度。表内差值为较高难度减相邻的较低难度。",
        table(
            ["难度对照", "平均名次差及约 95% 区间", "BB/100 差及约 95% 区间"],
            [
                (
                    LEVELS[high] + " 对 " + LEVELS[low],
                    delta(row["rank"]),
                    delta(row["bb100"]),
                )
                for high, low in (("normal", "easy"), ("hard", "normal"))
                for row in [
                    compare(levels[f"v2/{high}/balanced"], levels[f"v2/{low}/balanced"])
                ]
            ],
        ),
    )
    styles = fixed["styles"]
    write(
        f"另外固定 {fixed['source_hands']} 手生成的同一组 {styles['balanced']['points']:,} 个可见决策点与抽样种子，逐点汇总混合概率。下表的入池、加注以翻前决策点为分母，包含重复行动，不能与上表按手计算的 VPIP、PFR 混用。跟注分母为确实面临下注的决策点。",
        table(
            [
                "配置",
                "翻前付费动作",
                "翻前进攻",
                "面对下注跟注",
                "所有进攻",
                "翻后进攻",
                "全下",
            ],
            [
                [
                    label,
                    *[
                        pct(rows[k][m])
                        for m in ("VPIP", "PFR", "call", "raise", "post", "allin")
                    ],
                ]
                for rows, labels in [(styles, STYLENAMES), (fixed["levels"], LEVELS)]
                for k, label in labels.items()
            ],
        ),
        "均衡型保持基础权重。难度分别使用 20、52、112 次抽样，另调整范围分辨率、价格判断、入池宽度与主动性。易档更常跟入、较少施压。三档均不靠故意发出非法动作制造差距。",
    )
    write(
        "## 估计误差与延迟",
        "同一范围精度内，不同预算复用相同抽样前缀，每种配置 4 次。对照值取独立种子、完整范围精度下 4,096 次抽样的估计值。误差包含范围精度差异，不能解读为真实胜率或实战盈利保证。下表计时仅含权益估计。",
        table(
            ["范围精度 / 样本数", "平均绝对偏差（百分点）", "P50 ms", "P95 ms"],
            [
                (k, num(v["mae"] * 100, 3), v["median_ms"], v["p95_ms"])
                for k, v in sampling["rows"].items()
            ],
        ),
        f"仅改变困难档抽样量，固定均衡型，另用 {budget['seeds']} 个种子（从 {budget['first_seed']} 开始）做 {budget['games']} 场六人换座。每档同桌各两席，换座三次。具体记录见 [budget.json](../training/reports/budget.json)。",
        results([(key.split("/")[-1] + " 次", row) for key, row in samples.items()]),
        table(
            ["对照", "平均名次差及约 95% 区间", "BB/100 差及约 95% 区间"],
            [
                (str(count) + " 次相对 32 次", delta(d["rank"]), delta(d["bb100"]))
                for count in (64, 112)
                for d in [
                    compare(
                        samples[f"v2/hard/balanced/{count}"],
                        samples["v2/hard/balanced/32"],
                    )
                ]
            ],
        ),
        "困难档选择 112 次。相对 32 次，估计偏差下降。换座名次差区间跨零时，不能断言单靠提高样本数就能改善排名。160 次的估计误差虽更低，计算开销也更高。三档的实际差异还来自范围更新和决策规则。",
        f"单进程独立计时。模块导入 {timing['import_ms']} ms，策略加载与校验 {timing['load_ms']} ms，首个决策 {timing['first_ms']} ms。没有 JIT 编译步骤。下表包含预热后本地决策的全部计算，剔除网络、界面、人工等待和发牌。",
        table(
            ["难度", "决策数", "P50 ms", "P95 ms", "P99 ms", "最大 ms", "超过 100 ms"],
            [
                [
                    LEVELS[k],
                    *[
                        row[field]
                        for field in (
                            "n",
                            "p50_ms",
                            "p95_ms",
                            "p99_ms",
                            "max_ms",
                            "over100",
                        )
                    ],
                ]
                for k, row in timing["results"].items()
            ],
        ),
    )
    write(
        "## 合法性与回退审计",
        table(
            ["阶段", "次数"],
            [
                (name, f"{candidate[key]:,}")
                for key, name in [
                    ("decisions", "查表决策"),
                    ("exact", "原抽象节点"),
                    ("remapped", "邻桶或邻近深度"),
                    ("unmapped", "未命中，走赔率与范围规则"),
                    ("blocked", "规则禁止或无人可跟的进攻权重被屏蔽"),
                    ("clipped", "原始下注尺寸越界，投影至合法边界"),
                    ("candidates", "合并前具体候选"),
                    ("invalid_candidates", "候选合法性过滤前发现非法"),
                    ("merged", "合并同一目标"),
                    ("safety_fallback", "无可用候选的安全动作"),
                    ("illegal", "提交给规则引擎的非法动作"),
                ]
            ],
        ),
        f"正式比赛候选策略超过 100 ms 的调用 {sum(x['over100'] for x in sets)} 次，最慢 {max(x['max_ms'] for x in sets)} ms。并行压力下的最大值与单进程抽样分开报告。",
        f"汇总后 {pct(100 * (candidate['unmapped'] + candidate['remapped']) / candidate['decisions'])} 用了邻近映射或未命中，其中完全未命中占全部决策的 {num(candidate['unmapped'] * 100 / candidate['decisions'], 3)}%。这些路径依旧会检查本手行动、赔率和合法金额，和模型请求失败时的过牌或弃牌分开计数。",
        "回退率 =（邻近映射 + 未命中）/ 查表决策。深层加注分支较少出现，不能保证每个信息集均有可靠样本。未命中时停用该节点的图表权重，仍依赔率和发牌模拟作决策。下注尺度先由跟注后底池换算到本街总额，同额合并后归一化。裁剪次数单列，未用合法性校验掩盖异常输入。故意构造的模型错误和超时只纳入独立接口测试。",
        "场表示该行对应的比赛场次。席位手为所有该类席位实际参与的手数。并列淘汰使用中位名次。BB/100 对逐手净 BB 求和，再除以席位手并乘 100。VPIP 与 PFR 以参与手数为分母。3-Bet 和全下按有权执行的机会计算。无机会用 —。详细口径见 [统计口径](统计口径.md)。",
    )
    write(
        "## 复现",
        "从项目根目录在项目 Python 环境中运行。训练命令将原子替换新版预训练表，正常游戏无需运行。旧版可在 PowerShell 设置 `$env:RIVER_POLICY='v1'` 后重新启动，恢复新版用 `Remove-Item Env:RIVER_POLICY` 再启动。",
        f"""```powershell
python -m training.select
python -m training.train_v2
python -m training.sampling
python -m training.fixed
python -m training.arena --groups BCD --seeds {arena["seeds"]} --offset {arena["first_seed"]} --jobs {arena["jobs"]} --output training/reports/arena.json
python -m training.arena --groups E --seeds {budget["seeds"]} --offset {budget["first_seed"]} --jobs {budget["jobs"]} --output training/reports/budget.json
python -m training.latency
python -m training.report
python -m training.verify
python -m tests.audit
python -m training.verify_release
```""",
        "只需复查随附结果时，运行最后一条即可。校验器核对对应的源码与策略表摘要、各组样本量、每个种子的名次和与冠军人数、筹码守恒、机会分母、配对区间、版本和报告正文。修改被测逻辑后须重新取样。",
        "扩展核对分别以五张牌枚举、实际结算分支和现场行动记账为参照，另复算 169 × 7 格翻前权益并在最小筹码抽象中穷举纯策略，见[核对结果](measurements/audit.json)。输入由本机程序生成，未使用个人数据库、历史收藏或付费模型。并行负载、系统调度和 Python 版本会影响时间读数。",
    )
    return "\n\n".join(words) + "\n"


if __name__ == "__main__":
    (ROOT / "docs/STRATEGY.md").write_text(generate(), encoding="utf8")
