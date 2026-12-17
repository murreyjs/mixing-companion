"""The service core: `analyze_files`, `get_report` and `set_reference` as plain functions (F6
plan.md Phase 2, REQ-3, REQ-4, REQ-5, goals.md Decisions 5, 6 and 7).

Every output is dumped the way the MCP layer will send it and validated against its
`schemas/mcp/v0` output schema.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any
from uuid import UUID

import numpy as np
import pytest
import soundfile as sf  # pyright: ignore[reportMissingTypeStubs]

from mixcompanion.audio import Audio, read_audio, read_set
from mixcompanion.cli import main
from mixcompanion.contracts.generated.mcp.v0.analyze_files_input_schema import AnalyzeFilesInput
from mixcompanion.contracts.generated.mcp.v0.get_report_input_schema import GetReportInput
from mixcompanion.contracts.generated.mcp.v0.set_reference_input_schema import SetReferenceInput
from mixcompanion.contracts.generated.mcp.v0.set_reference_output_schema import (
    SetReferenceOutput,
)
from mixcompanion.contracts.generated.mcp.v0.validate_suggestions_input_schema import (
    ValidateSuggestionsInput,
)
from mixcompanion.contracts.generated.mix_report.v0.mix_report_schema import MixReport
from mixcompanion.contracts.generated.snapshot.v0.snapshot_schema import Snapshot
from mixcompanion.measures.loudness import LOUDNESS
from mixcompanion.report.build import report_json
from mixcompanion.service.core import Service, ServiceError
from mixcompanion.service.store import Inputs, ReportStore
from mixcompanion.validator import validate
from tests.schemas import ID_BASE, REPO_ROOT, schema_errors

GOLDEN_AUDIO = sorted((REPO_ROOT / "tests/golden/audio").glob("*.wav"))
F6 = Path(__file__).resolve().parents[1] / "fixtures" / "f6"
RATE = 48_000
ROUNDING = 0.01
"""Reports and `set_reference` round dB and LUFS to 0.01 (F5 Decision 13)."""
MCP = f"{ID_BASE}mcp/v0/"
GOAL_TARGETS: list[dict[str, Any]] = [
    {
        "measure": "band_overlap",
        "track": "Kick",
        "band_hz": {"low_hz": 60, "high_hz": 120},
        "direction": "decrease",
        "note": "less mud",
    },
]


def _write(
    path: Path,
    seconds: float = 1.0,
    *,
    rate: int = RATE,
    channels: int = 1,
    freq: float = 440.0,
    gain: float = 0.25,
) -> Path:
    t = np.arange(round(seconds * rate)) / rate
    tone = gain * np.sin(2 * np.pi * freq * t)
    sf.write(path, np.repeat(tone[:, None], channels, axis=1), rate, subtype="FLOAT")  # pyright: ignore[reportUnknownMemberType]
    return path


def _report_data(report: MixReport) -> dict[str, Any]:
    return json.loads(report_json(report))


def _output_data(output: SetReferenceOutput) -> dict[str, Any]:
    return json.loads(output.model_dump_json(exclude_unset=True))


def _analyze(service: Service, **fields: Any) -> MixReport:
    return service.analyze_files(AnalyzeFilesInput.model_validate(fields))


def _lufs(audio: Audio) -> float:
    value = LOUDNESS.measure(audio).integrated_lufs
    assert value is not None
    return value


@pytest.fixture
def service(tmp_path: Path) -> Service:
    return Service(ReportStore(tmp_path / "home"))


# --- analyze_files ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def golden(tmp_path_factory: pytest.TempPathFactory) -> tuple[dict[str, Any], dict[str, Any]]:
    """The service's report and the CLI's report on the golden audio."""
    service = Service(ReportStore(tmp_path_factory.mktemp("home")))
    report = _analyze(
        service, paths=[str(p) for p in GOLDEN_AUDIO], goal="Punchy", goal_targets=GOAL_TARGETS
    )
    out = tmp_path_factory.mktemp("cli") / "report.json"
    argv = ["analyze", *(str(p) for p in GOLDEN_AUDIO), "--goal", "Punchy", "--out", str(out)]
    assert main(argv) == 0
    return _report_data(report), json.loads(out.read_text(encoding="utf-8"))


def test_analyze_files_validates_against_the_output_schema(
    golden: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    report, _ = golden
    assert schema_errors(f"{MCP}analyze-files-output.schema.json", report) == []
    assert report["schema_version"] == "0.4.0"


def test_analyze_files_matches_the_cli(golden: tuple[dict[str, Any], dict[str, Any]]) -> None:
    report, cli = copy.deepcopy(golden)
    for data in (report, cli):
        del data["meta"]["report_id"], data["meta"]["created_at"]
    del report["meta"]["goal_targets"]
    assert report == cli


def test_analyze_files_carries_the_goal_and_goal_targets(
    golden: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    report, _ = golden
    assert report["meta"]["goal"] == "Punchy"
    assert report["meta"]["goal_targets"] == GOAL_TARGETS


def test_analyze_files_returns_the_summary_and_stores_full_detail(
    service: Service, tmp_path: Path
) -> None:
    report = _analyze(service, paths=[str(_write(tmp_path / "Pad.wav", 4.0))])
    assert "detail" not in _report_data(report)["tracks"][0]
    stored = service.store.get(report.meta.report_id)
    assert stored.report.tracks[0].detail is not None
    assert stored.inputs.paths == (str(tmp_path / "Pad.wav"),)


def test_analyze_files_with_master_and_tempo(service: Service, tmp_path: Path) -> None:
    kick = _write(tmp_path / "Kick.wav", 2.0)
    mix = _write(tmp_path / "Mix.wav", 2.0, channels=2)
    report = _analyze(service, paths=[str(kick)], master_path=str(mix), tempo=90)
    assert [t.kind.value for t in report.tracks] == ["audio", "master"]
    assert report.meta.section.tempo == 90
    stored = service.store.get(report.meta.report_id)
    assert stored.inputs.master_path == str(mix)
    assert stored.inputs.tempo == 90


def test_analyze_files_with_the_f6_snapshot(service: Service, tmp_path: Path) -> None:
    paths = [str(_write(tmp_path / f"{name}.wav")) for name in ("Kick", "Bass", "Drum Bus")]
    snapshot_path = str(F6 / "snapshot.json")
    report = _analyze(service, paths=paths, snapshot_path=snapshot_path)
    assert [(t.track_ref.name, t.track_ref.lom_id) for t in report.tracks] == [
        ("Kick", 22),
        ("Bass", 23),
        ("Drum Bus", 21),
    ]
    fixture = MixReport.model_validate_json((F6 / "report.json").read_bytes())
    assert report.meta.snapshot_hash == fixture.meta.snapshot_hash
    stored = service.store.get(report.meta.report_id)
    assert stored.inputs.snapshot_path == snapshot_path
    assert stored.snapshot.tracks[1].devices  # the snapshot object itself is stored


def test_reports_survive_a_restart(service: Service, tmp_path: Path) -> None:
    report = _analyze(service, paths=[str(_write(tmp_path / "Kick.wav"))])
    restarted = Service(ReportStore(service.store.home))
    got = restarted.get_report(GetReportInput(report_id=report.meta.report_id))
    assert _report_data(got) == _report_data(report)


# --- get_report ------------------------------------------------------------------------------


def test_get_report_summary_by_default_and_full_on_request(
    service: Service, tmp_path: Path
) -> None:
    report_id = _analyze(service, paths=[str(_write(tmp_path / "Pad.wav", 4.0))]).meta.report_id
    summary = _report_data(service.get_report(GetReportInput(report_id=report_id)))
    explicit = _report_data(
        service.get_report(
            GetReportInput.model_validate({"report_id": str(report_id), "detail": "summary"})
        )
    )
    full = _report_data(
        service.get_report(
            GetReportInput.model_validate({"report_id": str(report_id), "detail": "full"})
        )
    )
    assert summary == explicit
    assert "detail" not in summary["tracks"][0]
    assert full["tracks"][0]["detail"]["short_term_lufs"]["values"]
    for data in (summary, full):
        assert schema_errors(f"{MCP}get-report-output.schema.json", data) == []


def test_get_report_on_a_stored_fixture_report(service: Service) -> None:
    fixture = MixReport.model_validate_json((F6 / "report.json").read_bytes())
    snapshot_path = F6 / "snapshot.json"
    snapshot = Snapshot.model_validate_json(snapshot_path.read_bytes())
    service.store.put(fixture, Inputs(paths=("/stems/Kick.wav",)), snapshot, mix_lufs=None)
    got = service.get_report(GetReportInput(report_id=fixture.meta.report_id))
    assert got.findings == fixture.findings


def test_get_report_unknown_id_is_an_error(service: Service) -> None:
    with pytest.raises(ServiceError, match="00000000-0000-4000-8000-000000000000"):
        service.get_report(GetReportInput(report_id=UUID("00000000-0000-4000-8000-000000000000")))


# --- set_reference ---------------------------------------------------------------------------


def test_set_reference_before_any_report_has_zero_gain(service: Service, tmp_path: Path) -> None:
    ref = _write(tmp_path / "ref.wav", 2.0, channels=2)
    output = service.set_reference(SetReferenceInput(path=str(ref)))
    data = _output_data(output)
    assert schema_errors(f"{MCP}set-reference-output.schema.json", data) == []
    assert output.path == str(ref)
    assert output.loudness_match_gain_db == 0.0
    assert output.integrated_lufs == pytest.approx(_lufs(read_audio(ref)), abs=ROUNDING)
    assert output.crest_db is not None
    assert output.width == pytest.approx(0.0)
    assert len(output.band_energies) > 0


def test_set_reference_gain_matches_the_master(service: Service, tmp_path: Path) -> None:
    kick = _write(tmp_path / "Kick.wav", 2.0)
    mix = _write(tmp_path / "Mix.wav", 2.0, channels=2, gain=0.5)
    report = _analyze(service, paths=[str(kick)], master_path=str(mix))
    master = report.tracks[-1].summary.integrated_lufs
    assert master is not None
    ref = _write(tmp_path / "ref.wav", 2.0, gain=0.1)
    output = service.set_reference(SetReferenceInput(path=str(ref)))
    assert output.loudness_match_gain_db == pytest.approx(
        master - _lufs(read_audio(ref)), abs=ROUNDING
    )


def test_set_reference_gain_without_a_master_uses_the_summed_tracks(
    service: Service, tmp_path: Path
) -> None:
    a = _write(tmp_path / "A.wav", 2.0, freq=220.0)
    b = _write(tmp_path / "B.wav", 2.0, freq=330.0)
    _analyze(service, paths=[str(a), str(b)])
    audios = read_set([a, b]).audios
    mix = Audio(audios[0].samples + audios[1].samples, RATE)
    ref = _write(tmp_path / "ref.wav", 2.0, gain=0.1)
    output = service.set_reference(SetReferenceInput(path=str(ref)))
    assert output.loudness_match_gain_db == pytest.approx(
        _lufs(mix) - _lufs(read_audio(ref)), abs=ROUNDING
    )


def test_set_reference_sums_every_track_without_a_master(service: Service, tmp_path: Path) -> None:
    """F5 Decision 1: without a master the mix is every track summed, whatever its routing. In the
    F6 snapshot Kick goes to Drum Bus, and it's still counted (F6 goals.md Decision 5, Dec 16)."""
    kick = _write(tmp_path / "Kick.wav", 2.0, freq=60.0, gain=0.8)
    bass = _write(tmp_path / "Bass.wav", 2.0, freq=110.0)
    bus = _write(tmp_path / "Drum Bus.wav", 2.0, freq=250.0)
    _analyze(
        service, paths=[str(kick), str(bass), str(bus)], snapshot_path=str(F6 / "snapshot.json")
    )
    audios = read_set([kick, bass, bus]).audios
    mix = Audio(audios[0].samples + audios[1].samples + audios[2].samples, RATE)
    ref = _write(tmp_path / "ref.wav", 2.0, gain=0.1)
    output = service.set_reference(SetReferenceInput(path=str(ref)))
    expected = _lufs(mix) - _lufs(read_audio(ref))
    assert output.loudness_match_gain_db == pytest.approx(expected, abs=ROUNDING)


def test_set_reference_section_measures_only_that_part(service: Service, tmp_path: Path) -> None:
    quiet = 0.05 * np.sin(2 * np.pi * 440.0 * np.arange(2 * RATE) / RATE)
    loud = 0.5 * np.sin(2 * np.pi * 440.0 * np.arange(2 * RATE) / RATE)
    ref = tmp_path / "ref.wav"
    sf.write(ref, np.concatenate([quiet, loud]), RATE, subtype="FLOAT")  # pyright: ignore[reportUnknownMemberType]
    output = service.set_reference(
        SetReferenceInput.model_validate(
            {"path": str(ref), "section": {"start_seconds": 2.0, "end_seconds": 4.0}}
        )
    )
    expected = _lufs(Audio(loud[:, None], RATE))
    assert output.integrated_lufs == pytest.approx(expected, abs=0.01)


@pytest.mark.parametrize(
    "section",
    [
        {"start_seconds": 1.0, "end_seconds": 3.0},  # ends after the 2 s file
        {"start_seconds": 1.5, "end_seconds": 1.0},  # ends before it starts
        {"start_seconds": 1.0, "end_seconds": 1.3},  # under 400 ms
    ],
)
def test_set_reference_bad_section_is_an_error(
    service: Service, tmp_path: Path, section: dict[str, float]
) -> None:
    ref = _write(tmp_path / "ref.wav", 2.0)
    with pytest.raises(ServiceError, match="section"):
        service.set_reference(
            SetReferenceInput.model_validate({"path": str(ref), "section": section})
        )


def test_the_next_report_records_the_reference(service: Service, tmp_path: Path) -> None:
    mix = _write(tmp_path / "Mix.wav", 2.0, gain=0.5)
    ref = _write(tmp_path / "ref.wav", 2.0, gain=0.1)
    section = {"start_seconds": 0.0, "end_seconds": 2.0}
    service.set_reference(SetReferenceInput.model_validate({"path": str(ref), "section": section}))
    report = _analyze(
        service, paths=[str(_write(tmp_path / "Kick.wav", 2.0))], master_path=str(mix)
    )
    master = report.tracks[-1].summary.integrated_lufs
    assert master is not None
    assert report.meta.reference is not None
    assert report.meta.reference.path == str(ref)
    assert report.meta.reference.loudness_match_gain_db == pytest.approx(
        master - _lufs(read_audio(ref)), abs=ROUNDING
    )
    stored = service.store.get(report.meta.report_id)
    assert stored.inputs.reference is not None
    assert stored.inputs.reference.path == str(ref)
    assert stored.inputs.reference.section == (0.0, 2.0)
    assert schema_errors(f"{MCP}analyze-files-output.schema.json", _report_data(report)) == []


# --- errors (REQ-3, Decision 7) ---------------------------------------------------------------


def test_missing_file_is_an_error(service: Service, tmp_path: Path) -> None:
    with pytest.raises(ServiceError, match=r"nope\.wav"):
        _analyze(service, paths=[str(tmp_path / "nope.wav")])


def test_mismatched_sample_rates_are_an_error(service: Service, tmp_path: Path) -> None:
    a, b = _write(tmp_path / "a.wav"), _write(tmp_path / "b.wav", rate=44_100)
    with pytest.raises(ServiceError, match="sample rate"):
        _analyze(service, paths=[str(a), str(b)])


def test_unmatched_snapshot_track_is_an_error(service: Service, tmp_path: Path) -> None:
    snare = _write(tmp_path / "Snare.wav")
    with pytest.raises(ServiceError, match="Snare"):
        _analyze(service, paths=[str(snare)], snapshot_path=str(F6 / "snapshot.json"))


def test_missing_snapshot_is_an_error(service: Service, tmp_path: Path) -> None:
    kick = _write(tmp_path / "Kick.wav")
    with pytest.raises(ServiceError, match=r"gone\.json"):
        _analyze(service, paths=[str(kick)], snapshot_path=str(tmp_path / "gone.json"))


def test_tempo_with_a_snapshot_is_an_error(service: Service, tmp_path: Path) -> None:
    kick = _write(tmp_path / "Kick.wav")
    with pytest.raises(ServiceError, match="tempo"):
        _analyze(service, paths=[str(kick)], snapshot_path=str(F6 / "snapshot.json"), tempo=90)


@pytest.mark.parametrize("field", ["paths", "master_path", "snapshot_path"])
def test_relative_analyze_paths_are_refused(service: Service, tmp_path: Path, field: str) -> None:
    fields: dict[str, Any] = {"paths": [str(_write(tmp_path / "Kick.wav"))]}
    fields[field] = ["Kick.wav"] if field == "paths" else "relative/file"
    with pytest.raises(ServiceError, match="absolute"):
        _analyze(service, **fields)


def test_relative_reference_path_is_refused(service: Service) -> None:
    with pytest.raises(ServiceError, match="absolute"):
        service.set_reference(SetReferenceInput(path="ref.wav"))


def test_missing_reference_is_an_error(service: Service, tmp_path: Path) -> None:
    with pytest.raises(ServiceError, match=r"nope\.wav"):
        service.set_reference(SetReferenceInput(path=str(tmp_path / "nope.wav")))


# --- validate_suggestions --------------------------------------------------------------------


SUGGESTION: dict[str, Any] = {
    "finding_ids": ["f3"],
    "track": "Kick",
    "device": "EQ Eight",
    "parameter": "1 Gain A",
    "change": "Cut band 1 by 3 dB",
    "rationale": "f3",
    "value": {"amount": -3.0, "unit": "dB", "relative": True},
}


def _store_f6_fixture(service: Service) -> MixReport:
    report = MixReport.model_validate_json((F6 / "report.json").read_bytes())
    snapshot = Snapshot.model_validate_json((F6 / "snapshot.json").read_bytes())
    service.store.put(report, Inputs(paths=("/fixture/Kick.wav",)), snapshot, mix_lufs=None)
    return report


def test_validate_suggestions_checks_against_the_stored_report_and_snapshot(
    service: Service,
) -> None:
    report = _store_f6_fixture(service)
    request = ValidateSuggestionsInput.model_validate(
        {
            "report_id": str(report.meta.report_id),
            "suggestions": [SUGGESTION, {**SUGGESTION, "finding_ids": ["f99"]}],
        }
    )
    output = service.validate_suggestions(request)
    snapshot = service.store.get(report.meta.report_id).snapshot
    assert output == validate(report, snapshot, request.suggestions)
    assert [r.status.value for r in output.results] == ["accepted", "rejected"]


def test_validate_suggestions_with_an_unknown_report_is_an_error(service: Service) -> None:
    request = ValidateSuggestionsInput.model_validate(
        {"report_id": str(UUID(int=7)), "suggestions": [SUGGESTION]}
    )
    with pytest.raises(ServiceError, match="no report with id"):
        service.validate_suggestions(request)
