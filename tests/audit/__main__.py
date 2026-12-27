"""Run python -m tests.audit with the project Python. Uses synthetic data only."""

import argparse
import json
from pathlib import Path

from . import policy, ranks, rules, stats

ROOT = Path(__file__).resolve().parents[2]


def run():
    if not __debug__:
        raise RuntimeError("Run these checks without -O")
    temp = ROOT / ".review"
    temp.mkdir(exist_ok=True)
    result = {}
    for name, check in [
        ("rules", rules.audit),
        ("ranks", ranks.audit),
        ("policy", policy.audit),
        ("tables", policy.check_tables),
        ("stats", lambda: stats.audit(temp)),
    ]:
        result[name] = check()
        print(name, result[name], flush=True)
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
