"""Checked, shared contract of the solver and on-disk inference model."""

import json
import math
from functools import lru_cache
from pathlib import Path

from .game import BUCKETS, CAPS, MODELS, manifest, public_nodes
from .ranks import HANDS

FILE = Path(__file__).with_name("policy_v2.json")


def probability(v):
    return type(v) in (int, float) and 0 <= v <= 1 and math.isfinite(v)


def validate(data):
    if not isinstance(data, dict) or any(
        data.get(k) != v for k, v in manifest().items()
    ):
        raise ValueError("策略表版本或动作定义不一致")
    n = data.get("buckets")
    if type(n) is not int or n not in BUCKETS:
        raise ValueError("牌力桶数量不受支持")
    if type(data.get("seed")) is not int or any(
        type(data.get(k)) is not int or data[k] < 1
        for k in ("river", "turn", "preflop_samples")
    ):
        raise ValueError("训练参数不完整")
    rates = data.get("preflop")
    if not isinstance(rates, dict) or rates.keys() != HANDS.keys():
        raise ValueError("缺少起手牌类别")
    for row in rates.values():
        if (
            not isinstance(row, list)
            or len(row) != 7
            or not all(map(probability, row))
            or sorted(row, reverse=True) != row
        ):
            raise ValueError("起手牌权益不合法")
    nodes = {
        k: v
        for model in MODELS
        for cap in CAPS
        for k, v in public_nodes(model, cap).items()
    }
    rows = data.get("rows")
    if not isinstance(rows, dict) or rows.keys() != nodes.keys():
        raise ValueError("策略节点缺失")
    for key, grid in rows.items():
        if not isinstance(grid, list) or len(grid) != n:
            raise ValueError("信息集维度异常")
        node = nodes[key]
        moves = len(node.edges())
        if not node.path and not all(grid):
            raise ValueError("根节点覆盖不全")
        visits = 0
        for row in grid:
            if row is None:
                continue
            if not (
                isinstance(row, list)
                and len(row) == moves + 1
                and type(row[0]) is int
                and row[0] > 0
                and all(map(probability, row[1:]))
                and abs(sum(row[1:]) - 1) < 1e-6
            ):
                raise ValueError("策略概率、访问数或动作维度错误")
            visits += row[0]
        # Only non-traversing seats contribute to the exported average.
        # On the first street seats alternate and the root is always reached.
        samples = data["river" if node.model == "R" else "turn"]
        warmup = samples // 10
        odd = samples // 2 - warmup // 2
        available = samples - warmup - odd if len(node.path) % 2 else odd
        if visits > available or (not node.path and visits != available):
            raise ValueError("策略访问数与训练样本不符")
    return data


@lru_cache(maxsize=1)
def load():
    return validate(json.loads(FILE.read_text(encoding="utf8")))
