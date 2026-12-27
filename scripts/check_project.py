"""Rebuild and check both policies from the project root, using only test data.

Run with the project's dev Python. Add --browser for the Edge regression set,
--audit for the slower independent calculations, or both. Performance and
endurance measurements are separate so they can run without competing tests.
"""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
SCRATCH = ROOT / ".review"
CLIENT = ROOT / "frontend"
PYTHON = [sys.executable, "-B"]
SUITES = (
    "browser_smoke",
    "settings_qa",
    "deck_qa",
    "visual_qa",
    "table_qa",
    "chips_qa",
    "betting_qa",
    "career_qa",
    "presentation_qa",
    "adaptive_qa",
    "sound_qa",
    "sync_qa",
    "focus_qa",
    "reveal_qa",
    "spectator_qa",
    "deadline_qa",
    "recovery_qa",
    "replay_sync_qa",
)


def environment():
    env = os.environ.copy()
    env.pop("RIVER_POLICY", None)
    env.pop("PYTEST_ADDOPTS", None)
    env.update(PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1")
    for name, folder in {
        "RIVER_DATA": "isolated",
        "RIVER_QA": "qa",
        "HYPOTHESIS_STORAGE_DIRECTORY": "hypothesis",
        "NPM_CONFIG_CACHE": "npm",
        "TEMP": "tmp",
        "TMP": "tmp",
        "TMPDIR": "tmp",
    }.items():
        location = SCRATCH / folder
        location.mkdir(parents=True, exist_ok=True)
        env[name] = str(location)
    return env


def run(env, *args, cwd=ROOT):
    print("+", *args, flush=True)
    subprocess.run(args, cwd=cwd, env=env, check=True)


def quality(env):
    run(env, *PYTHON, "-m", "scripts.release_version")
    binary = CLIENT / "node_modules/.bin"
    suffix = ".cmd" if os.name == "nt" else ""
    files = ("backend", "scripts", "tests", "training")
    run(
        env,
        *PYTHON,
        "-m",
        "ruff",
        "format",
        "--isolated",
        "--no-cache",
        "--check",
        *files,
    )
    run(
        env,
        *PYTHON,
        "-m",
        "ruff",
        "check",
        "--isolated",
        "--no-cache",
        "--select",
        "E4,E7,E9,F,I",
        *files,
    )
    run(env, binary / ("prettier" + suffix), "--check", "src", cwd=CLIENT)
    run(env, binary / ("tsc" + suffix), "--noEmit", "--noUnusedLocals", cwd=CLIENT)
    run(env, "npm" + suffix, "run", "build", cwd=CLIENT)
    run(env, *PYTHON, "scripts/collect_licenses.py", "--check")


def regression(env, policy):
    result = SCRATCH / f"pytest-{policy}.xml"
    run(
        {**env, "RIVER_POLICY": policy},
        *PYTHON,
        "-m",
        "pytest",
        "-q",
        "-p",
        "no:cacheprovider",
        "--junitxml",
        result,
    )
    cases = ElementTree.parse(result).findall(".//testcase")
    if not cases or any(list(c) for c in cases):
        raise RuntimeError(
            f"Expected all {policy} tests to run without skips or errors"
        )
    return len(cases)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--browser", action="store_true", help="requires Microsoft Edge"
    )
    parser.add_argument(
        "--audit", action="store_true", help="includes 10,000 synthetic matches"
    )
    args = parser.parse_args()
    env = environment()
    quality(env)
    counts = {v: regression(env, v) for v in ("v2", "v1")}
    run(env, *PYTHON, "-m", "training.verify_release")
    completed = []
    if args.browser:
        for suite in SUITES:
            run(env, *PYTHON, "-m", f"tests.{suite}")
            completed.append(suite)
    if args.audit:
        run(env, *PYTHON, "-m", "tests.audit", "--output", SCRATCH / "audit.json")
    [entry] = (CLIENT / "dist/assets").glob("index-*.js")
    result = dict(
        version=(ROOT / "VERSION").read_text(encoding="ascii").strip(),
        pytest=counts,
        suites_passed=completed,
        production_frontend=entry.name,
        audit=args.audit,
    )
    (SCRATCH / "checks.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf8"
    )
    print("Checks passed.", result)


if __name__ == "__main__":
    main()
