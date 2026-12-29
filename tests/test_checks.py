"""Exercise the same selection used by local development and read-only PR CI."""

import json
import re
import subprocess

import pytest

from scripts.check_scope import MEASUREMENTS, MODULES, ROOT, changed_files, select
from scripts.release_files import version
from scripts.release_report import build


def test_docs_do_not_build_or_open_a_browser():
    plan = select({"README.md", "docs/玩家说明.txt", "docs/measurements/old.json"})
    assert plan.level == "L1" and plan.tests and not plan.suites
    assert "tests/test_release_version.py" in plan.tests


@pytest.mark.parametrize(
    ("path", "test", "suite"),
    [
        ("frontend/src/ui/saves.css", "saves", "saves_qa"),
        ("frontend/src/ui/Standings.tsx", "saves", "table_qa"),
        ("frontend/src/ui/SettingsDialog.tsx", "transport", "settings_qa"),
        ("frontend/src/ui/Preferences.tsx", "media", "sound_qa"),
        ("frontend/src/career/History.tsx", "career", "replay_sync_qa"),
        ("frontend/src/table/RaiseAmount.tsx", "edge_regressions", "betting_qa"),
        ("frontend/src/media/clock.ts", "media", "adaptive_qa"),
        ("frontend/src/media/Atmosphere.tsx", "media", "menu_qa"),
        ("frontend/src/media/useTheatre.ts", "media", "replay_sync_qa"),
        ("tests/deadline_qa.py", "session", "deadline_qa"),
    ],
)
def test_module_runs_related_units_and_browser_only(path, test, suite):
    plan = select({path})
    assert plan.level == "L2" and plan.policies == ("v2",)
    assert f"tests/test_{test}.py" in plan.tests
    assert {"browser_smoke", suite} <= set(plan.suites)
    assert not plan.audit and not set(MEASUREMENTS).intersection(plan.suites)


def test_mixed_changes_combine_modules_and_raise_the_minimum():
    paths = {"frontend/src/ui/SaveList.tsx", "frontend/src/table/Table.tsx"}
    focused = select(paths)
    assert {"saves_qa", "betting_qa"} <= set(focused.suites)
    assert {
        "tests/test_saves.py",
        "tests/test_projection.py",
        "tests/test_transport.py",
    } <= set(focused.tests)
    for path in (
        "backend/poker/storage/saves.py",
        "backend/poker/api.py",
        "VERSION",
        ".gitattributes",
        "scripts/release_files.json",
        ".github/workflows/release.yml",
        "training/report.py",
    ):
        plan = select(paths | {path})
        assert plan.level == "L3" and not plan.tests
        assert set(focused.suites) <= set(plan.suites)
        assert {
            "settings_qa",
            "menu_qa",
            "career_qa",
            "replay_sync_qa",
            "sound_qa",
        } <= set(plan.suites)
        assert plan.policies == ("v2",) and not plan.audit


@pytest.mark.parametrize("item", ["Slider.tsx", "slider.css"])
def test_shared_slider_includes_all_consumers(item):
    plan = select({"frontend/src/ui/" + item})
    assert plan.level == "L3"
    assert {"settings_qa", "betting_qa", "replay_sync_qa", "sound_qa"} <= set(
        plan.suites
    )


@pytest.mark.parametrize(
    "path",
    [
        "backend/poker/engine/betting.py",
        "backend/poker/agents/v2/policy_v2.json",
        "backend/poker/analysis/career.py",
        "training/train_v2.py",
        "requirements-runtime.lock",
        "unknown/file",
    ],
)
def test_core_and_unknown_inputs_require_complete_acceptance(path):
    plan = select({"VERSION", "README.md", path})
    assert plan == select(None) == select([], "L4")
    assert plan.policies == ("v2", "v1") and not plan.tests and plan.audit
    assert set(MEASUREMENTS) <= set(plan.suites)
    assert len(set(plan.suites)) == len(plan.suites)


def test_explicit_module_and_legacy_flags():
    plan = select([], "L2", "saves")
    assert "saves_qa" in plan.suites and "visual_qa" not in plan.suites
    both = select([], "L3", browser=True, audit=True)
    assert both.audit and both.policies == ("v2", "v1")
    assert set(both.suites) == set(select([], "L4").suites) - set(MEASUREMENTS)


def test_suites_match_the_installed_source():
    functional = {p.stem for p in (ROOT / "tests").glob("*_qa.py")} - {
        "offline_qa",
        "report_qa",
    }
    assert set(select([], "L4").suites) == functional | {"browser_smoke"}
    for module in MODULES:
        assert all((ROOT / test).is_file() for test in select([], "L2", module).tests)


def test_git_includes_removed_moved_staged_and_untracked_files(tmp_path):
    def git(*args):
        subprocess.run(
            [
                "git",
                "-c",
                "user.name=Test",
                "-c",
                "user.email=tests@users.noreply.github.com",
                "-c",
                "commit.gpgsign=false",
                "-c",
                "core.hooksPath=.git/unused",
                *args,
            ],
            cwd=tmp_path,
            check=True,
        )

    git("init", "--quiet", "--initial-branch=main")
    (tmp_path / "core.py").write_bytes(b"fixture\n")
    (tmp_path / "VERSION").write_bytes(b"initial\n")
    git("add", ".")
    git("commit", "-qm", "base")
    git("mv", "core.py", "README.md")
    git("commit", "-qm", "move")
    (tmp_path / "VERSION").unlink()
    (tmp_path / "档案.txt").write_bytes(b"new\n")
    git("add", "--", "档案.txt")
    (tmp_path / "new.py").write_bytes(b"new\n")
    assert changed_files("HEAD~1", tmp_path) == {
        "core.py",
        "README.md",
        "VERSION",
        "档案.txt",
        "new.py",
    }
    assert changed_files("missing-ref", tmp_path) is None


@pytest.mark.parametrize(
    "override",
    [{"version": "old"}, {"level": "L3"}, {"audit": False}, {"suites_passed": []}],
)
def test_offline_report_rejects_partial_or_stale_checks(tmp_path, override):
    evidence = dict(
        version=version(), level="L4", audit=True, suites_passed=select([], "L4").suites
    )
    (tmp_path / "checks.json").write_text(
        json.dumps(evidence | override), encoding="utf8"
    )
    output = tmp_path / "report.html"
    with pytest.raises(ValueError, match="--level L4"):
        build(tmp_path / "qa", output)
    assert not output.exists()


def test_pr_is_read_only_and_release_never_selects_from_a_partial_tree():
    workflow = (ROOT / ".github/workflows/checks.yml").read_text(encoding="utf8")
    assert "pull_request:" in workflow and "pull_request_target" not in workflow
    assert (
        "contents: read" in workflow
        and ": write" not in workflow
        and "secrets." not in workflow
    )
    assert "persist-credentials: false" in workflow and "fetch-depth: 0" in workflow
    assert (
        "github.event.pull_request.base.sha" in workflow
        and '--base "$env:BASE"' in workflow
    )
    assert "workflow_dispatch:" in workflow and "default: L4" in workflow
    assert (
        "github.event_name == 'workflow_dispatch' && inputs.level == 'L4'" in workflow
    )
    assert ".review/qa/*.png" in workflow and ".review/checks.json" in workflow
    assert (
        "scripts.check_archive" in workflow and "scripts/check_project.py" in workflow
    )
    assert not re.search(r"(?m)^\s*(?:-\s*)?uses:\s*(?!\S+@[a-f0-9]{40}\b)\S", workflow)
    assert '"scripts/check_project.py", "--level", "L3"' in (
        ROOT / "scripts/ci_release.py"
    ).read_text(encoding="utf8")
