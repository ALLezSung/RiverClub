"""Tie comparisons to the policies, engine and benchmark that produced them.

The digest is for reproducibility. Normalise Git's Windows checkout line ends.
Replay, UI, storage, and remote-model code do not enter local tournaments.
"""

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def measured_inputs(study=None):
    poker = ROOT / "backend/poker"
    agents = poker / "agents"
    files = [
        *(agents / "v2").glob("*.py"),
        agents / "v2/policy_v2.json",
        agents / "policy.json",
        *(
            agents / (mod + ".py")
            for mod in (
                "local",
                "price",
                "randomness",
                "abstraction",
            )
        ),
        *(
            poker / "engine" / (mod + ".py")
            for mod in (
                "__init__",
                "settings",
                "positions",
                "betting",
                "line",
                "settlement",
            )
        ),
        ROOT / "training/arena.py",
        ROOT / "training/opponents.py",
    ]
    if study in ("fixed", "sampling", "latency"):
        files.extend([ROOT / f"training/{study}.py", ROOT / "training/fixtures.py"])
        if study == "latency":
            files.append(agents / "registry.py")
    elif study is not None:
        raise ValueError(f"Unknown measurement {study}")
    return {
        path.relative_to(ROOT).as_posix(): hashlib.sha256(
            path.read_bytes().replace(b"\r\n", b"\n")
        ).hexdigest()
        for path in sorted(files)
    }


def verify_inputs(inputs, study=None):
    current = measured_inputs(study)
    if inputs != current:
        changed = sorted(
            name
            for name in set(current) | set(inputs)
            if current.get(name) != inputs.get(name)
        )
        raise ValueError(
            "策略、引擎或评估代码有变更，需重做对照 · " + ", ".join(changed)
        )


def save_study(path, study, inputs, record):
    verify_inputs(inputs, study)
    path.parent.mkdir(exist_ok=True, parents=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(
        json.dumps(dict(inputs=inputs, **record), indent=2) + "\n", encoding="utf-8"
    )
    temp.replace(path)
