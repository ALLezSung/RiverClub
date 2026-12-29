"""Choose checks from a Git diff, or run an explicit level in any source tree.

Use --plan to inspect the selection, --module saves for a focused check or
--level L4 for a complete local run including adaptive stability checks.
"""

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from time import perf_counter
from xml.etree import ElementTree

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.check_scope import MODULES, ROOT, changed_files, jobs, select, stability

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


def build_client(env):
    suffix = ".cmd" if os.name == "nt" else ""
    run(env, CLIENT / "node_modules/.bin" / ("vite" + suffix), "build", cwd=CLIENT)


def verify_source(archive):
    """Check the unpacked native build against its actual input before testing."""
    from scripts.check_archive import verify
    from scripts.release_files import source
    from scripts.verify_portable import inspect_archive

    inspect_archive(archive, "source")
    verify(archive, source())


def quality(env, level, source_zip=None):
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
    if level >= "L3":
        run(env, *PYTHON, "scripts/collect_licenses.py", "--check")
        if source_zip:
            verify_source(source_zip)
            return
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


def write_result(result, filename="checks.json"):
    (SCRATCH / filename).write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf8"
    )
    print("Checks passed.", result)


def collect(parts, plan, profile, version, commit):
    """Only combine complete, disjoint evidence from this L4 run."""
    groups = jobs(plan, profile)
    if set(parts) != set(groups) or not commit or plan.level != "L4" or not profile:
        raise ValueError("Expected all L4 jobs for one commit")
    entries = set()
    for name, expected in groups.items():
        part = parts[name]
        if (
            part["commit"] != commit
            or part["version"] != version
            or part["level"] != plan.level
            or tuple(part["suites_passed"]) != expected
            or part["audit"] != (name == "core")
            or part["stability"] != (profile if "endurance_qa" in expected else None)
        ):
            raise ValueError(f"Unexpected L4 evidence for {name}")
        if expected:
            entries.add(part["production_frontend"])
    counts = parts["core"]["pytest"]
    if (
        set(counts) != set(plan.policies)
        or min(counts.values()) <= 0
        or len(entries) != 1
    ):
        raise ValueError("Missing policy tests or inconsistent frontend builds")
    return {
        **parts["core"],
        "suites_passed": plan.suites,
        "stability": profile,
        "endurance_sha256": parts["measure"]["endurance_sha256"],
        "production_frontend": entries.pop(),
        "seconds": max(part["seconds"] for part in parts.values()),
    }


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
        "--source-zip",
        type=Path,
        help="check an independent L3 build against its input ZIP",
    )
    parser.add_argument(
        "--stability", action="store_true", help="run the PR stability profile locally"
    )
    parser.add_argument(
        "--ci-job",
        choices=("plan", "core", "table", "play", "measure", "collect"),
        help=argparse.SUPPRESS,
    )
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
    if args.source_zip and (args.level != "L3" or args.ci_job):
        parser.error("--source-zip requires a standalone --level L3 build")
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
        if not args.module and not args.source_zip and args.level not in ("L1", "L4")
        else set()
    )
    if paths is None and args.level == "auto":
        print(
            "No reliable Git comparison. Running L4. Use --level to choose explicitly."
        )
    plan = select(
        paths, args.level, args.module, browser=args.browser, audit=args.audit
    )
    selected = stability(paths, args.level, args.module)
    # A PR owns the automatic probe. No local file can waive a CI check.
    local = (
        args.stability or args.level == "L4" or (paths is None and args.level == "auto")
    )
    profile = selected if args.ci_job or local else None
    groups = jobs(plan, profile)
    part = args.ci_job
    if part == "plan":
        if not args.plan:
            parser.error("CI planning requires --plan")
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf8") as output:
            print("jobs=" + json.dumps(list(groups)), file=output)
            if plan.level == "L4" and profile:
                print("report=true", file=output)
    elif part and part != "collect" and part not in groups:
        parser.error(f"Unexpected job {part} for {plan.level}")
    suites = groups.get(part, tuple(s for group in groups.values() for s in group))
    core = part in (None, "core", "plan")
    probe = profile if "endurance_qa" in suites else None
    deferred = selected and not part and not local and args.level == "auto"
    print(
        plan.level,
        "pytest:",
        (plan.policies, plan.tests or "all") if core else "off",
        "Edge:",
        suites,
        "audit:",
        core and plan.audit,
        "stability:",
        probe or (f"{selected} (PR only)" if deferred else "off"),
        flush=True,
    )
    if args.plan:
        return
    if not __debug__:
        raise RuntimeError("Run checks without -O")
    version = (ROOT / "VERSION").read_text(encoding="ascii").strip()
    commit = os.getenv("GITHUB_SHA") if part else None
    if part == "collect":
        parts = {
            p.stem.removeprefix("part-"): json.loads(p.read_bytes())
            for p in SCRATCH.glob("part-*.json")
        }
        write_result(collect(parts, plan, profile, version, commit))
        return
    env = environment()
    filename = f"part-{part}.json" if part else "checks.json"
    (SCRATCH / filename).unlink(missing_ok=True)
    start = perf_counter()
    counts = {}
    if core:
        quality(env, plan.level, args.source_zip)
    if suites:
        build_client(env)
    if core:
        counts = {
            policy: regression(env, policy, plan.tests) for policy in plan.policies
        }
        if plan.level >= "L3":
            run(env, *PYTHON, "-m", "training.verify_release")
        if plan.audit:
            run(env, *PYTHON, "-m", "tests.audit", "--output", SCRATCH / "audit.json")
    for suite in suites:
        extra = ["--profile", profile] if suite == "endurance_qa" else []
        run(env, *PYTHON, "-m", f"tests.{suite}", *extra)
    result = dict(
        version=version,
        commit=commit,
        level=plan.level,
        seconds=round(perf_counter() - start, 2),
        pytest=counts,
        suites_passed=suites,
        audit=core and plan.audit,
        stability=probe,
    )
    if suites:
        [entry] = (CLIENT / "dist/assets").glob("index-*.js")
        result["production_frontend"] = entry.name
    if probe:
        data = (SCRATCH / "qa/endurance.json").read_bytes()
        result["endurance_sha256"] = hashlib.sha256(data).hexdigest()
    write_result(result, filename)


if __name__ == "__main__":
    main()
