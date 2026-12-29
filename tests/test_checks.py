"""Exercise the same selection used by local development and read-only PR CI."""

import hashlib
import json
import re
import subprocess
import sys

import pytest

from scripts import check_project
from scripts.check_scope import (
    MEASUREMENTS,
    MODULES,
    ROOT,
    changed_files,
    jobs,
    select,
    stability,
)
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


@pytest.mark.parametrize(
    "path,profile",
    [
        ("README.md", None),
        ("frontend/src/table/art.ts", None),
        ("frontend/src/table/SeatInfo.tsx", None),
        ("frontend/src/ui/SettingsDialog.tsx", None),
        ("frontend/src/ui/Standings.tsx", None),
        ("frontend/src/media/theatre.css", None),
        ("frontend/src/ui/slider.css", None),
        ("scripts/package_release.py", None),
        ("backend/poker/engine/betting.py", "short"),
        ("backend/poker/storage/saves.py", "short"),
        ("frontend/src/table/RaiseAmount.tsx", "short"),
        ("frontend/src/media/mixer.ts", "targeted"),
        ("frontend/src/table/Scene.tsx", "targeted"),
        ("frontend/src/table/Surface.tsx", "targeted"),
        ("frontend/src/career/Replay.tsx", "targeted"),
        ("frontend/src/useSession.ts", "targeted"),
        ("backend/poker/session/__init__.py", "targeted"),
        ("backend/poker/analysis/review.py", "targeted"),
        ("tests/endurance_qa.py", "targeted"),
        ("unknown/file", "targeted"),
    ],
)
def test_stability_is_independent_of_functional_coverage(path, profile):
    paths = {"docs/历史.md", path}
    assert stability(paths) == profile
    plan = select(paths)
    groups = jobs(plan, profile)
    suites = [s for group in groups.values() for s in group]
    assert len(suites) == len(set(suites))
    assert set(suites) == set(plan.suites) | ({"endurance_qa"} if profile else set())
    assert ("endurance_qa" in suites) == bool(profile)
    assert "core" in groups
    if plan.level == "L1":
        assert groups == {"core": ()}
    if profile == "targeted":
        assert "endurance_qa" in groups["measure"]


def test_automatic_stability_has_one_owner_and_no_partial_tree_shortcut(
    tmp_path, capsys, monkeypatch
):
    paths = {"backend/poker/storage/saves.py", "frontend/src/career/Replay.tsx"}
    monkeypatch.setattr(check_project, "changed_files", lambda base: paths)
    output = tmp_path / "output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))

    def plan(*args):
        monkeypatch.setattr(sys, "argv", ["check_project.py", "--plan", *args])
        check_project.main()
        return capsys.readouterr().out

    local = plan()
    assert "targeted (PR only)" in local and "endurance_qa" not in local
    assert "endurance_qa" in plan("--stability")
    assert "endurance_qa" in plan("--ci-job", "plan")
    assert "measure" in json.loads(output.read_text().removeprefix("jobs="))
    assert "endurance_qa" in plan("--ci-job", "measure")
    assert "endurance_qa" not in plan("--ci-job", "core")
    assert "endurance_qa" in plan("--level", "L4")
    paths = None
    assert "stability: targeted" in plan()
    native = plan("--level", "L3", "--source-zip", "input.zip")
    assert "stability: off" in native and "endurance_qa" not in native


def test_manual_l4_evidence_must_be_disjoint_complete_and_from_the_same_build():
    full = select([], "L4")
    groups = jobs(full, "targeted")
    assert set(groups) == {"core", "play", "table", "measure"}
    assert set(groups["measure"]) == set(MEASUREMENTS)
    assert not groups["core"]
    parts = {
        name: dict(
            commit="tested",
            version=version(),
            level="L4",
            audit=name == "core",
            pytest={"v1": 3, "v2": 3} if name == "core" else {},
            suites_passed=suites,
            stability="targeted" if name == "measure" else None,
            endurance_sha256="digest" if name == "measure" else None,
            production_frontend="build.js",
            seconds=len(suites) + 1,
        )
        for name, suites in groups.items()
    }

    def combine(evidence):
        return check_project.collect(evidence, full, "targeted", version(), "tested")

    combined = combine(parts)
    assert combined["suites_passed"] == full.suites
    assert combined["seconds"] == max(row["seconds"] for row in parts.values())
    assert combined["stability"] == "targeted"
    assert combined["endurance_sha256"] == "digest"
    for name, override in (
        ("play", {"commit": "other"}),
        ("measure", {"stability": "short"}),
        ("table", {"production_frontend": "stale.js"}),
        ("table", {"suites_passed": groups["play"]}),
        ("core", {"audit": False}),
        ("core", {"pytest": {"v2": 3}}),
    ):
        with pytest.raises(ValueError):
            combine(parts | {name: parts[name] | override})
    with pytest.raises(ValueError):
        combine({k: v for k, v in parts.items() if k != "measure"})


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
        version=version(),
        level="L4",
        audit=True,
        stability="targeted",
        suites_passed=select([], "L4").suites,
    )
    (tmp_path / "checks.json").write_text(
        json.dumps(evidence | override), encoding="utf8"
    )
    output = tmp_path / "report.html"
    with pytest.raises(ValueError, match="--level L4"):
        build(tmp_path / "qa", output)
    assert not output.exists()


@pytest.mark.parametrize("defect", ["different-run", "failed", "different-profile"])
def test_report_binds_the_successful_stability_sample_to_the_run(tmp_path, defect):
    qa = tmp_path / "qa"
    qa.mkdir()
    profile = "short" if defect == "different-profile" else "targeted"
    data = json.dumps(dict(profile=profile, passed=defect != "failed")).encode()
    (qa / "endurance.json").write_bytes(data)
    record = dict(
        version=version(),
        level="L4",
        audit=True,
        stability="targeted",
        suites_passed=select([], "L4").suites,
        endurance_sha256="old"
        if defect == "different-run"
        else hashlib.sha256(data).hexdigest(),
    )
    (tmp_path / "checks.json").write_text(json.dumps(record), encoding="utf8")
    with pytest.raises(ValueError, match="stability evidence"):
        build(qa, tmp_path / "index.html")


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
    assert "needs: [plan, verify]" in workflow and "if: always()" in workflow
    assert 'test "$PLAN" = success && test "$VERIFY" = success' in workflow
    assert "fromJSON(needs.plan.outputs.jobs)" in workflow
    assert "--ci-job plan" in workflow and '--ci-job "$env:PART"' in workflow
    assert "--ci-job collect" in workflow and "digest-mismatch: error" in workflow
    for name in ("checks", "release"):
        text = (ROOT / f".github/workflows/{name}.yml").read_text(encoding="utf8")
        limits = [
            int(s) for s in re.findall(r"^    timeout-minutes: (\d+)$", text, re.M)
        ]
        assert len(limits) == text.count("    runs-on:") and max(limits) <= 10
        assert "continue-on-error" not in text and "--seconds" not in text
