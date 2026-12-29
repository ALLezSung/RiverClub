"""Map changed inputs to the existing pytest modules and Edge scenarios."""

import subprocess
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QUICK = ("checks", "release_version", "release_archive")
# Dependencies deliberately overlap. A save touches both session ordering and
# the independent statistics journal. Shared controls affect multiple screens.
MODULES = {
    "saves": (
        "saves transport commit session projection review_session_02 review_stats_02 career rules_review",
        "saves_qa menu_qa sync_qa recovery_qa spectator_qa",
    ),
    "settings": (
        "media session transport integration review_session_02",
        "settings_qa menu_qa focus_qa recovery_qa sync_qa sound_qa",
    ),
    "career": (
        "career projection review review_stats_02",
        "career_qa replay_sync_qa menu_qa",
    ),
    "table": (
        "edge_regressions media projection",
        "table_qa chips_qa betting_qa deck_qa visual_qa reveal_qa presentation_qa",
    ),
    "media": (
        "media projection review_session_02",
        "adaptive_qa sound_qa focus_qa settings_qa presentation_qa reveal_qa menu_qa table_qa replay_sync_qa",
    ),
    "session": (
        "session integration transport commit review_session_02",
        "sync_qa spectator_qa deadline_qa recovery_qa",
    ),
}
RELEASE = "saves_qa settings_qa menu_qa career_qa replay_sync_qa table_qa sound_qa sync_qa recovery_qa"
MEASUREMENTS = ("performance_qa", "interaction_qa", "endurance_qa")


@dataclass(frozen=True)
class Plan:
    level: str
    tests: tuple[str, ...]  # Empty means all pytest tests.
    suites: tuple[str, ...]
    policies: tuple[str, ...]
    audit: bool


def changed_files(base, root=ROOT):
    """Include commits, both sides of moves, index, worktree and new files."""

    def git(*args):
        return subprocess.check_output(
            ["git", *args], cwd=root, stderr=subprocess.PIPE
        ).decode("utf-8")

    try:
        if Path(git("rev-parse", "--show-toplevel").strip()).resolve() != root:
            return None  # A source ZIP inside another checkout.
        ref = git("merge-base", "--", base, "HEAD").strip()
        diff = ("diff", "--no-ext-diff", "--no-renames", "--name-only", "-z")
        names = git(*diff, "--cached", ref, "--") + git(*diff, "--")
        names += git("ls-files", "-z", "--others", "--exclude-standard")
        return set(names.split("\0")) - {""}
    except (OSError, subprocess.CalledProcessError, UnicodeError):
        return None


def impact(path):
    if path in (
        "docs/STRATEGY.md",
        "STRATEGY.md",
        "training/report.py",
        "training/verify_release.py",
    ):
        return "L3", ()
    if path in ("README.md", "CHANGELOG.md", "CONTRIBUTING.md", "AGENTS.md") or (
        path.startswith("docs/")
        and path.endswith((".md", ".txt", ".html", ".png", ".json"))
    ):
        return "L1", ()
    if path.startswith(("backend/poker/storage/", "tests/fixtures/")):
        return "L3", ("saves", "career")
    if path == "backend/poker/api.py" or path.startswith(
        ("backend/poker/session/", "frontend/src/useSession.")
    ):
        return "L3", ("saves", "settings", "career", "session")
    if path.startswith("frontend/src/"):
        item = path.removeprefix("frontend/src/")
        if item in ("ui/SaveList.tsx", "ui/saves.css"):
            return "L2", ("saves",)
        if item == "ui/Standings.tsx":
            return "L2", ("saves", "table")
        if item in ("ui/Slider.tsx", "ui/slider.css"):
            return "L3", ("settings", "career", "table", "media")
        if item in ("ui/Settings.tsx", "ui/SettingsDialog.tsx", "ui/prefs.css"):
            return "L2", ("settings",)
        if item == "ui/Preferences.tsx":
            return "L2", ("settings", "media")
        if item in (
            "main.tsx",
            "types.ts",
            "style.css",
            "ui/Dialog.tsx",
            "ui/IconButton.tsx",
        ):
            return "L3", ("settings", "saves", "career", "table", "media")
        folder = item.partition("/")[0]
        if folder in ("career", "table", "media"):
            return "L2", (folder,)
    if path.startswith(("frontend/public/audio/", "assets/masters/")):
        return "L3", ("media",)
    if path in (
        "VERSION",
        "LICENSE",
        "NOTICE",
        ".gitignore",
        ".gitattributes",
        "Start.bat",
        "requirements-dev.txt",
        "frontend/package.json",
        "frontend/package-lock.json",
        "frontend/vite.config.ts",
        "frontend/tsconfig.json",
        "frontend/index.html",
        "tests/offline_qa.py",
        "tests/report_qa.py",
        "tests/browser_smoke.py",
        "tests/interaction_qa.py",
    ) or path.startswith(
        (
            "scripts/",
            ".github/workflows/",
            "licenses/",
            "tests/test_",
        )
    ):
        return "L3", ()
    for module, (_, suites) in MODULES.items():
        if path in {f"tests/{suite}.py" for suite in suites.split()}:
            return "L2", (module,)
    # Rules, policy, accounting, runtime libraries, evaluation data and anything
    # unrecognised get independent calculations and long-running tests.
    return "L4", ()


def select(paths, level="auto", module=None, *, browser=False, audit=False):
    risks = [impact(path) for path in paths] if paths is not None else [("L4", ())]
    if level == "auto":
        level = max((risk for risk, _ in risks), default="L1")
    affected = {name for _, names in risks for name in names}
    if module:
        affected = {module}
    if level == "L4" or browser or (level == "L2" and not affected):
        affected = set(MODULES)
    tests = set(QUICK)
    suites = set()
    if level != "L1":
        suites.add("browser_smoke")
        for name in affected:
            units, scenarios = MODULES[name]
            tests.update(units.split())
            suites.update(scenarios.split())
    if level >= "L3":
        tests.clear()
        suites.update(RELEASE.split())
    return Plan(
        level,
        tuple(f"tests/test_{test}.py" for test in sorted(tests)),
        tuple(sorted(suites)) + (MEASUREMENTS if level == "L4" else ()),
        ("v2", "v1") if level == "L4" or browser or audit else ("v2",),
        level == "L4" or audit,
    )
