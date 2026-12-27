"""Single process cold start and prewarmed decision costs, excluding all UI and delays."""

import platform
import sys
from collections import Counter
from pathlib import Path
from time import perf_counter_ns

from .provenance import measured_inputs, save_study


def ms(start):
    return (perf_counter_ns() - start) / 1e6


def main():
    start = perf_counter_ns()
    from backend.poker.agents.registry import resolve
    from backend.poker.agents.v2.actions import valid
    from training.fixtures import examples, panels

    imported = ms(start)
    start = perf_counter_ns()
    policy = resolve("v2")
    loading = ms(start)
    assert policy.version == "river-mccfr-v2"
    opening = next(examples())[1]
    start = perf_counter_ns()
    policy.choose(opening, "hard", 17)
    first = ms(start)
    source = list(panels(120))
    scenarios = {}
    for mode in ("easy", "normal", "hard"):
        for v in source[:64]:
            policy.choose(v, mode, 1)
        counter = Counter()
        samples = []
        for i, v in enumerate(source):
            start = perf_counter_ns()
            choice = policy.choose(v, mode, i, stats=counter)
            samples.append(ms(start))
            assert valid(v, choice)
        ordered = sorted(samples)
        scenarios[mode] = dict(
            n=len(ordered),
            p50_ms=round(ordered[len(ordered) // 2], 5),
            p95_ms=round(ordered[int(len(ordered) * 0.95)], 5),
            p99_ms=round(ordered[int(len(ordered) * 0.99)], 5),
            max_ms=round(max(ordered), 5),
            over100=sum(t > 100 for t in ordered),
            counts=dict(counter),
        )
    return dict(
        version=policy.version,
        python=sys.version.split()[0],
        os=platform.platform(),
        import_ms=round(imported, 4),
        load_ms=round(loading, 4),
        first_ms=round(first, 4),
        jit=False,
        results=scenarios,
    )


if __name__ == "__main__":
    inputs = measured_inputs("latency")
    measurements = main()
    save_study(Path("training/reports/latency.json"), "latency", inputs, measurements)
    print(measurements["load_ms"], measurements["first_ms"])
    for mode, row in measurements["results"].items():
        print(mode, row["n"], row["p50_ms"], row["p95_ms"], row["max_ms"])
