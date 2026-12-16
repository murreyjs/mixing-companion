"""Runs `mixcompanion analyze` on generated fault-suite files, as a user would, and returns the
report after checking it against the mix report schema. `analyze_with_masking` builds the same
report in process with the deferred masking rule on (F5 Phase 9), for the suite's masking xfails."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from faults import generate as gen

from mixcompanion.audio import read_set
from mixcompanion.cli import main
from mixcompanion.relations.reference import measure_reference
from mixcompanion.report.build import build_report, report_json
from mixcompanion.session.offline import load_snapshot, match_tracks, synthetic_snapshot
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


def analyze_with_masking(
    files: gen.CaseFiles, *, snapshot: Path | None = SNAPSHOT
) -> dict[str, Any]:
    """The default report `analyze` gives, plus the masking rule (`build_report(masking=True)`).
    The CLI has no switch for it, so this mirrors the CLI's steps in process."""
    audio_set = read_set([*files.tracks, files.master])
    if snapshot is None:
        loaded = synthetic_snapshot(
            files.tracks,
            master=files.master,
            length_seconds=audio_set.frames / audio_set.sample_rate,
        )
    else:
        loaded = load_snapshot(snapshot)
    tracks = match_tracks(files.tracks, loaded, master=files.master)
    reference = None if files.reference is None else measure_reference(files.reference)
    built = build_report(
        list(zip(tracks, audio_set.audios, strict=True)),
        loaded,
        reference=reference,
        masking=True,
    )
    report: dict[str, Any] = json.loads(report_json(built))
    assert schema_errors(MIX_REPORT_ID, report) == []
    return report
