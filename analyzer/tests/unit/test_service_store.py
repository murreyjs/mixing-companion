"""The report store (F6 plan.md Phase 2, REQ-9, goals.md Decision 6).

Each report lives under `<home>/reports/<report_id>/` as `report.json` (full detail),
`inputs.json`, `snapshot.json` and `mix.json` (the mix loudness that `set_reference` matches
against). A new store on the same folder sees everything an earlier one wrote, which is how
reports survive a daemon restart.
"""

from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path
from uuid import UUID

import pytest

from mixcompanion.contracts.generated.mix_report.v0.mix_report_schema import (
    Band,
    Direction,
    GoalTarget,
    MixReport,
)
from mixcompanion.contracts.generated.snapshot.v0.snapshot_schema import Snapshot
from mixcompanion.service.store import (
    Inputs,
    ReferenceInput,
    ReportStore,
    ServiceError,
    default_home,
)

F6 = Path(__file__).resolve().parents[1] / "fixtures" / "f6"
REPORT_ID = UUID("0f6a1b2c-3d4e-4f5a-8b6c-7d8e9f0a1b2c")


def _report() -> MixReport:
    return MixReport.model_validate_json((F6 / "report.json").read_bytes())


def _snapshot() -> Snapshot:
    return Snapshot.model_validate_json((F6 / "snapshot.json").read_bytes())


def _inputs() -> Inputs:
    return Inputs(
        paths=("/stems/Kick.wav", "/stems/Bass.wav", "/stems/Drum Bus.wav"),
        master_path="/stems/Master.wav",
        snapshot_path="/sets/f6.json",
        tempo=None,
        goal="Tighter low end",
        goal_targets=(
            GoalTarget(
                measure="band_overlap",
                track="Bass",
                band_hz=Band(low_hz=60, high_hz=120),
                direction=Direction.decrease,
            ),
        ),
        reference=ReferenceInput(path="/refs/reference.wav", section=(30.0, 60.0)),
    )


def _with_id(report: MixReport, report_id: UUID, minutes: int = 0) -> MixReport:
    created = report.meta.created_at + timedelta(minutes=minutes)
    meta = report.meta.model_copy(update={"report_id": report_id, "created_at": created})
    return report.model_copy(update={"meta": meta})


def test_put_then_get_returns_everything(tmp_path: Path) -> None:
    store = ReportStore(tmp_path)
    store.put(_report(), _inputs(), _snapshot(), mix_lufs=-9.5)
    stored = store.get(REPORT_ID)
    assert stored.report == _report()
    assert stored.inputs == _inputs()
    assert stored.snapshot == _snapshot()
    assert stored.mix_lufs == -9.5


def test_files_are_written_under_the_report_id(tmp_path: Path) -> None:
    ReportStore(tmp_path).put(_report(), _inputs(), _snapshot(), mix_lufs=None)
    folder = tmp_path / "reports" / str(REPORT_ID)
    assert sorted(p.name for p in folder.iterdir()) == [
        "inputs.json",
        "mix.json",
        "report.json",
        "snapshot.json",
    ]
    assert MixReport.model_validate_json((folder / "report.json").read_bytes()) == _report()
    assert Snapshot.model_validate_json((folder / "snapshot.json").read_bytes()) == _snapshot()
    inputs = json.loads((folder / "inputs.json").read_text(encoding="utf-8"))
    assert inputs["paths"] == ["/stems/Kick.wav", "/stems/Bass.wav", "/stems/Drum Bus.wav"]
    assert inputs["reference"] == {"path": "/refs/reference.wav", "section": [30.0, 60.0]}


def test_reports_survive_a_restart(tmp_path: Path) -> None:
    ReportStore(tmp_path).put(_report(), _inputs(), _snapshot(), mix_lufs=-9.5)
    restarted = ReportStore(tmp_path)
    stored = restarted.get(str(REPORT_ID))
    assert stored.report == _report()
    assert stored.inputs == _inputs()
    assert stored.snapshot == _snapshot()
    assert stored.mix_lufs == -9.5


def test_minimal_inputs_round_trip(tmp_path: Path) -> None:
    inputs = Inputs(paths=("/a.wav",))
    ReportStore(tmp_path).put(_report(), inputs, _snapshot(), mix_lufs=None)
    stored = ReportStore(tmp_path).get(REPORT_ID)
    assert stored.inputs == inputs
    assert stored.mix_lufs is None


def test_unknown_id_is_an_error(tmp_path: Path) -> None:
    store = ReportStore(tmp_path)
    with pytest.raises(ServiceError, match="00000000-0000-4000-8000-000000000000"):
        store.get(UUID("00000000-0000-4000-8000-000000000000"))


def test_a_malformed_id_is_an_error_not_a_path(tmp_path: Path) -> None:
    with pytest.raises(ServiceError, match="report id"):
        ReportStore(tmp_path).get("../../etc")


def test_a_leftover_temp_file_is_ignored(tmp_path: Path) -> None:
    """A crash mid-write leaves only a temp file; the report isn't there until report.json is."""
    folder = tmp_path / "reports" / str(REPORT_ID)
    folder.mkdir(parents=True)
    (folder / "report.json.tmp").write_text('{"half": ', encoding="utf-8")
    store = ReportStore(tmp_path)
    with pytest.raises(ServiceError):
        store.get(REPORT_ID)
    assert store.latest() is None
    store.put(_report(), _inputs(), _snapshot(), mix_lufs=None)
    assert ReportStore(tmp_path).get(REPORT_ID).report == _report()
    assert not any(p.suffix == ".tmp" for p in folder.iterdir())


def test_latest_is_none_when_empty(tmp_path: Path) -> None:
    assert ReportStore(tmp_path).latest() is None


def test_latest_is_the_last_put(tmp_path: Path) -> None:
    store = ReportStore(tmp_path)
    second = UUID("11111111-1111-4111-8111-111111111111")
    store.put(_with_id(_report(), second, minutes=5), _inputs(), _snapshot(), mix_lufs=None)
    store.put(_report(), _inputs(), _snapshot(), mix_lufs=None)
    latest = store.latest()
    assert latest is not None
    assert latest.report.meta.report_id == REPORT_ID


def test_latest_after_a_restart_is_the_newest_on_disk(tmp_path: Path) -> None:
    store = ReportStore(tmp_path)
    newer = UUID("11111111-1111-4111-8111-111111111111")
    store.put(_with_id(_report(), newer, minutes=5), _inputs(), _snapshot(), mix_lufs=None)
    store.put(_report(), _inputs(), _snapshot(), mix_lufs=None)
    latest = ReportStore(tmp_path).latest()
    assert latest is not None
    assert latest.report.meta.report_id == newer


def test_home_comes_from_the_environment(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("MIXCOMPANION_HOME", str(tmp_path / "home"))
    assert default_home() == tmp_path / "home"


def test_home_defaults_to_a_dot_folder(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv("MIXCOMPANION_HOME", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))  # what Path.home() reads on Windows
    assert default_home() == tmp_path / ".mixcompanion"
