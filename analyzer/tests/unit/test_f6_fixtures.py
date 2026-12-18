"""The F6 test snapshot and report (F6 plan.md Phase 1).

`tests/fixtures/f6/` holds the session the service, validator and MCP tests run against: a
snapshot whose devices cover every validator rule, and a report with findings f1-f5 measured
against it. They must stay valid and agree on the snapshot hash, or the later tests would be
checking suggestions against a report from another session.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from mixcompanion.contracts.generated.mix_report.v0.mix_report_schema import MixReport
from mixcompanion.contracts.generated.snapshot.v0.snapshot_schema import Snapshot
from mixcompanion.session.hashing import snapshot_hash
from tests.schemas import MIX_REPORT_ID, SNAPSHOT_ID, schema_validator

F6 = Path(__file__).resolve().parents[1] / "fixtures" / "f6"


def _load(name: str) -> Any:
    return json.loads((F6 / name).read_text(encoding="utf-8"))


def test_snapshot_validates() -> None:
    data = _load("snapshot.json")
    assert list(schema_validator(SNAPSHOT_ID).iter_errors(data)) == []  # pyright: ignore[reportUnknownMemberType]
    Snapshot.model_validate(data)


def test_report_validates() -> None:
    data = _load("report.json")
    assert list(schema_validator(MIX_REPORT_ID).iter_errors(data)) == []  # pyright: ignore[reportUnknownMemberType]
    MixReport.model_validate(data)


def test_report_is_measured_against_the_snapshot() -> None:
    snapshot = Snapshot.model_validate(_load("snapshot.json"))
    assert _load("report.json")["meta"]["snapshot_hash"] == snapshot_hash(snapshot)


def test_report_has_goal_targets() -> None:
    report = MixReport.model_validate(_load("report.json"))
    assert report.meta.goal_targets


def test_findings_name_snapshot_tracks() -> None:
    snapshot = _load("snapshot.json")
    report = _load("report.json")
    refs = {json.dumps(t["track_ref"], sort_keys=True) for t in snapshot["tracks"]}
    assert [f["id"] for f in report["findings"]] == ["f1", "f2", "f3", "f4", "f5"]
    for finding in report["findings"]:
        for track in finding["tracks"]:
            assert json.dumps(track, sort_keys=True) in refs, finding["id"]
