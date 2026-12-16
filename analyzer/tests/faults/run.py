"""Runs `mixcompanion analyze` on generated fault-suite files, as a user would, and returns the
report after checking it against the mix report schema."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from faults import generate as gen

from mixcompanion.cli import main
from tests.schemas import MIX_REPORT_ID, REPO_ROOT, schema_errors

FAULTS_DIR = REPO_ROOT / "tests" / "faults"
SNAPSHOT = FAULTS_DIR / "snapshot.json"


def analyze(
    files: gen.CaseFiles, out_dir: Path, *, snapshot: Path | None = SNAPSHOT
) -> dict[str, Any]:
    """The default report on `files`, with `--reference` when they have one and the fixture
    snapshot unless `snapshot` is None (offline names from the file names)."""
    out = out_dir / "report.json"
    args = ["analyze", *map(str, files.tracks), "--master", str(files.master), "--out", str(out)]
    if snapshot is not None:
        args += ["--snapshot", str(snapshot)]
    if files.reference is not None:
        args += ["--reference", str(files.reference)]
    assert main(args) == 0
    report: dict[str, Any] = json.loads(out.read_text(encoding="utf-8"))
    assert schema_errors(MIX_REPORT_ID, report) == []
    return report
