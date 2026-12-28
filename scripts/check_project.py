"""Choose checks from a Git diff, or run an explicit level in any source tree.

Use --plan to inspect the selection, --module saves for a focused check or
--level L4 to run every suite including the half-hour endurance exercise.
"""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from time import perf_counter
from xml.etree import ElementTree

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.check_scope import MODULES, ROOT, changed_files, select

SCRATCH = ROOT / ".review"
CLIENT = ROOT / "frontend"
PYTHON = [sys.executable, "-B"]


def environment():
    env = os.environ.copy()
    for name in ("RIVER_POLICY", "PYTEST_ADDOPTS", "RC_CSS", "RC_PROBE", "RC_SAMPLES"):
        env.pop(name, None)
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


def quality(env, level):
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
    if level >= "L2":
        # npm run build repeats the typecheck above. Run its production step.
        run(env, binary / ("vite" + suffix), "build", cwd=CLIENT)
    if level >= "L3":
        run(env, *PYTHON, "scripts/collect_licenses.py", "--check")
        output = SCRATCH / "source"
        run(env, *PYTHON, "-m", "scripts.package_release", "--output", output)
        run(
            env,
            *PYTHON,
            "-m",
            "scripts.verify_portable",
            "source",
            "--directory",
            output,
        )


def regression(env, policy, tests):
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
        *tests,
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
        "--level", choices=("auto", "L1", "L2", "L3", "L4"), default="auto"
    )
    parser.add_argument(
        "--base",
        default="origin/main",
        help="Git commit or branch for change detection",
    )
    parser.add_argument("--module", choices=MODULES, help="run L2 for one module")
    parser.add_argument(
        "--plan",
        action="store_true",
        help="display the selection without running tests",
    )
    parser.add_argument(
        "--browser", action="store_true", help="also run all functional Edge scenarios"
    )
    parser.add_argument(
        "--audit", action="store_true", help="include independent calculations"
    )
    args = parser.parse_args()
    if args.browser or args.audit:
        if args.level != "auto" or args.module:
            parser.error("Use --browser/--audit without --module or --level")
        args.level = "L3"  # Preserve the original flags without starting a soak test.
    if args.module:
        if args.level not in ("auto", "L2"):
            parser.error("--module is only for L2")
        args.level = "L2"
    paths = (
        changed_files(args.base)
        if not args.module and args.level not in ("L1", "L4")
        else set()
    )
    if paths is None and args.level == "auto":
        print(
            "No reliable Git comparison. Running L4. Use --level to choose explicitly."
        )
    plan = select(
        paths, args.level, args.module, browser=args.browser, audit=args.audit
    )
    print(
        plan.level,
        "pytest:",
        plan.policies,
        plan.tests or "all",
        "Edge:",
        plan.suites,
        "audit:",
        plan.audit,
        flush=True,
    )
    if args.plan:
        return
    if not __debug__:
        raise RuntimeError("Run checks without -O")
    env = environment()
    start = perf_counter()
    quality(env, plan.level)
    counts = {policy: regression(env, policy, plan.tests) for policy in plan.policies}
    if plan.level >= "L3":
        run(env, *PYTHON, "-m", "training.verify_release")
    if plan.audit:
        run(env, *PYTHON, "-m", "tests.audit", "--output", SCRATCH / "audit.json")
    for suite in plan.suites:
        extra = ["--seconds", "1800", "--hands", "3"] if suite == "endurance_qa" else []
        run(env, *PYTHON, "-m", f"tests.{suite}", *extra)
    result = dict(
        version=(ROOT / "VERSION").read_text(encoding="ascii").strip(),
        level=plan.level,
        seconds=round(perf_counter() - start, 2),
        pytest=counts,
        suites_passed=plan.suites,
        audit=plan.audit,
    )
    if plan.level >= "L2":
        [entry] = (CLIENT / "dist/assets").glob("index-*.js")
        result["production_frontend"] = entry.name
    (SCRATCH / "checks.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf8"
    )
    print("Checks passed.", result)


if __name__ == "__main__":
    main()
