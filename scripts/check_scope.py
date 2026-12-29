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
    # Keep independent calculations for rules, policy, accounting and unknowns.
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


def stability(paths, level="auto", module=None):
    """Resource lifetime is a separate risk from rules and data integrity."""
    if level == "L1":
        return None
    if module:
        return "targeted" if module in ("media", "table", "career") else "short"
    if paths is None or level == "L4":
        return "targeted"
    profile = "short" if level in ("L2", "L3") else None
    for path in paths:
        if (
            path.endswith((".css", ".svg", ".png", ".webp", ".ico"))
            or impact(path)[0] == "L1"
            or path
            in (
                "frontend/src/ui/IconButton.tsx",
                "frontend/src/ui/Standings.tsx",
                "frontend/src/ui/Settings.tsx",
                "frontend/src/ui/SettingsDialog.tsx",
                "frontend/src/table/SeatInfo.tsx",
                "frontend/src/table/art.ts",
                "frontend/src/table/chipArt.ts",
                "frontend/src/table/courts.ts",
            )
        ):
            continue
        if path.startswith("frontend/src/media/") or path in (
            "frontend/src/main.tsx",
            "frontend/src/useSession.ts",
            "frontend/src/table/Scene.tsx",
            "frontend/src/table/Surface.tsx",
            "frontend/src/table/Chips.tsx",
            "frontend/src/table/deck.ts",
            "frontend/src/career/Replay.tsx",
            "backend/poker/engine/replay.py",
            "backend/poker/analysis/review.py",
            "backend/poker/api.py",
            "backend/poker/session/__init__.py",
            "backend/poker/session/decisions.py",
            "backend/poker/session/delivery.py",
            "tests/edge.py",
            "tests/endurance_qa.py",
            "tests/replay_sync_qa.py",
        ):
            return "targeted"
        if path.startswith(("backend/", "frontend/", "training/", "assets/")):
            profile = "short"
        elif impact(path)[0] == "L4":
            return "targeted"
    return profile


def jobs(plan, profile):
    """Partition the same suites once, with no shared browser or output folder."""
    suites = [s for s in plan.suites if s != "endurance_qa"]
    if profile:
        suites.append("endurance_qa")
    groups = {"core": []}
    # Small changes pay for only one runner. The full layout sweep alone takes
    # about 100 s, so keep it apart from broad menu/session regressions.
    split = len(suites) > 12 and "visual_qa" in suites
    measure = (
        plan.audit or profile == "targeted" or len(suites) > 10 or "visual_qa" in suites
    )
    table = MODULES["table"][1].split()
    for suite in suites:
        if suite in MEASUREMENTS and measure:
            job = "measure"
        elif split and suite in table:
            job = "table"
        elif plan.audit:
            job = "play"
        else:
            job = "core"
        groups.setdefault(job, []).append(suite)
    return {name: tuple(group) for name, group in groups.items()}
