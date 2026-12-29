"""Run python -m tests.audit with the project Python. Uses synthetic data only."""

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from . import policy, ranks, rules, stats

ROOT = Path(__file__).resolve().parents[2]


def run():
    if not __debug__:
        raise RuntimeError("Run these checks without -O")
    temp = ROOT / ".review"
    temp.mkdir(exist_ok=True)
    # The independent rules ledger takes about as long as the other four
    # checks together. Keep all seeds and assertions, and only one DB writer.
    with ProcessPoolExecutor(max_workers=2) as pool:
        checks = {
            "rules": pool.submit(rules.audit),
            "ranks": pool.submit(ranks.audit),
            "policy": pool.submit(policy.audit),
            "tables": pool.submit(policy.check_tables),
            "stats": pool.submit(stats.audit, temp),
        }
        result = {name: task.result() for name, task in checks.items()}
    for name, report in result.items():
        print(name, report, flush=True)
    reference = json.loads(
        (ROOT / "training/reports/training.json").read_text(encoding="utf8")
    )
    assert result["tables"]["river_gap"] == reference["final_street_br"]
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    output = parser.parse_args().output
    result = run()
    if output:
        output.write_text(
            json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf8"
        )
