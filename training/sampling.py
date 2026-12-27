"""Fixed situations, matched RNG prefixes and independent high-budget reference."""

from collections import defaultdict
from pathlib import Path
from random import Random
from statistics import mean, median
from time import perf_counter_ns

from backend.poker.agents.v2.equity import estimate
from backend.poker.agents.v2.spot import Spot

from .fixtures import panels
from .opponents import warm
from .provenance import measured_inputs, save_study


def study():
    warm()
    source = list(panels(48))
    Random(373).shuffle(source)
    tested = defaultdict(list)
    observed = defaultdict(int)
    for view in source:
        s = Spot.parse(view)
        if not s.street and not (s.closing or len(s.attacks) > 1 or s.pressure >= 1.2):
            continue
        if observed[s.street] >= 18:
            continue
        observed[s.street] += 1
        k = sum(observed.values())
        ref = estimate(s, Random(71301 + k), 4096, 1.0).share
        for precision, counts in [
            (0.15, [20, 32]),
            (0.62, [32, 52, 64]),
            (1.0, [32, 64, 96, 112, 160]),
        ]:
            for count in counts:
                for j in range(4):
                    start = perf_counter_ns()
                    value = estimate(s, Random(j + 11 * k), count, precision).share
                    ms = (perf_counter_ns() - start) / 1e6
                    tested[f"{precision}/{count}"].append((abs(ref - value), ms))
    rows = {}
    for k, pairs in tested.items():
        errors, times = zip(*pairs)
        rows[k] = dict(
            n=len(pairs),
            mae=round(mean(errors), 6),
            median_ms=round(median(times), 4),
            p95_ms=round(sorted(times)[int(len(times) * 0.95)], 4),
        )
        print(k, rows[k], flush=True)
    return dict(views=dict(observed), reference=4096, rows=rows)


if __name__ == "__main__":
    inputs = measured_inputs("sampling")
    save_study(Path("training/reports/sampling.json"), "sampling", inputs, study())
