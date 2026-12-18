"""`mixcompanion analyze` (F4 plan Phase 7, REQ-9, REQ-10, goals.md Decisions 13 and 14)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import soundfile as sf  # pyright: ignore[reportMissingTypeStubs]

import mixcompanion.cli as cli
from mixcompanion.cli import main
from mixcompanion.session.hashing import snapshot_hash
from mixcompanion.session.offline import load_snapshot, synthetic_snapshot
from tests.schemas import MIX_REPORT_ID, REPO_ROOT, SNAPSHOT_ID, schema_errors
from tests.unit.test_findings import KEY_PATTERN

GOLDEN_AUDIO = sorted((REPO_ROOT / "tests/golden/audio").glob("*.wav"))
RATE = 48_000
SCRIPT = Path(sys.executable).parent / "mixcompanion"


def _write(path: Path, seconds: float = 1.0, rate: int = RATE, channels: int = 1) -> Path:
    t = np.arange(round(seconds * rate)) / rate
    tone = 0.25 * np.sin(2 * np.pi * 440.0 * t)
    sf.write(path, np.repeat(tone[:, None], channels, axis=1), rate, subtype="FLOAT")  # pyright: ignore[reportUnknownMemberType]
    return path


def _run(capsys: pytest.CaptureFixture[str], *args: str | Path) -> tuple[int, str, str]:
    code = main(["analyze", *(str(a) for a in args)])
    out, err = capsys.readouterr()
    return code, out, err


@pytest.fixture(scope="module")
def golden_report(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    out = tmp_path_factory.mktemp("report") / "report.json"
    assert main(["analyze", *(str(p) for p in GOLDEN_AUDIO), "--out", str(out)]) == 0
    return json.loads(out.read_text(encoding="utf-8"))


# --- the golden audio ------------------------------------------------------------------------


def test_report_on_the_golden_audio_validates_against_the_schema(
    golden_report: dict[str, Any],
) -> None:
    assert len(GOLDEN_AUDIO) > 10
    assert schema_errors(MIX_REPORT_ID, golden_report) == []
    assert [t["track_ref"]["name"] for t in golden_report["tracks"]] == [
        p.stem for p in GOLDEN_AUDIO
    ]
    assert golden_report["meta"]["capture"] == {"mode": "offline", "probes": []}


def test_golden_findings_are_ranked_and_keyed(golden_report: dict[str, Any]) -> None:
    findings: list[dict[str, Any]] = golden_report["findings"]
    assert findings, "the golden audio has an out-of-phase file, so at least one finding"
    assert len(findings) <= 12
    assert [f["id"] for f in findings] == [f"f{i}" for i in range(1, len(findings) + 1)]
    severities = [f["severity"] for f in findings]
    assert severities == sorted(severities, reverse=True)
    assert all(KEY_PATTERN.match(f["key"]) for f in findings)
    assert len({f["key"] for f in findings}) == len(findings)
    assert all(t["summary"]["band_energies"] == [] for t in golden_report["tracks"])


def test_every_measure_version_is_a_placeholder(golden_report: dict[str, Any]) -> None:
    versions = golden_report["meta"]["measure_versions"]
    assert set(versions) == {
        "crest",
        "loudness",
        "bands",
        "transients",
        "stereo",
        "reference_delta",
        "findings",
    }
    assert {v["status"] for v in versions.values()} == {"placeholder"}


def test_the_section_is_the_shortest_golden_file(golden_report: dict[str, Any]) -> None:
    section = golden_report["meta"]["section"]
    shortest = min(sf.info(str(p)).duration for p in GOLDEN_AUDIO)  # pyright: ignore[reportUnknownMemberType]
    assert section["end_seconds"] == pytest.approx(shortest)
    assert section["end_beats"] == pytest.approx(shortest * 2)  # 120 BPM
    assert section["sample_rate"] == RATE


# --- output and options ----------------------------------------------------------------------


def test_report_goes_to_stdout_as_indented_json(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    code, out, err = _run(capsys, _write(tmp_path / "Kick.wav"), "--goal", "Tight low end")
    assert code == 0, err
    assert out.startswith("{\n  ")
    data = json.loads(out)
    assert data["meta"]["goal"] == "Tight low end"
    assert "detail" not in data["tracks"][0]
    assert err == ""


def test_out_writes_the_file_and_prints_nothing(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    out_path = tmp_path / "nested" / "report.json"
    code, out, _ = _run(capsys, _write(tmp_path / "Kick.wav"), "--out", out_path)
    assert code == 0
    assert out == ""
    assert schema_errors(MIX_REPORT_ID, json.loads(out_path.read_text(encoding="utf-8"))) == []


def test_detail_full_adds_the_short_term_series(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    code, out, _ = _run(capsys, _write(tmp_path / "Pad.wav", seconds=4.0), "--detail", "full")
    assert code == 0
    data = json.loads(out)
    series = data["tracks"][0]["detail"]["short_term_lufs"]
    assert series["hop_seconds"] == pytest.approx(0.1)
    assert len(series["values"]) > 0
    assert len(data["tracks"][0]["detail"]["band_energies"]) == 31
    assert len(data["tracks"][0]["detail"]["region_energies"]) == 10
    assert schema_errors(MIX_REPORT_ID, data) == []


def test_master_and_tempo_shape_the_synthetic_snapshot(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    kick, mix = _write(tmp_path / "Kick.wav", 2.0), _write(tmp_path / "Mix.wav", 2.0, channels=2)
    snapshot_out = tmp_path / "snapshot.json"
    code, out, _ = _run(
        capsys, kick, "--master", mix, "--tempo", "90", "--snapshot-out", snapshot_out
    )
    assert code == 0
    report = json.loads(out)
    assert [(t["kind"], t["track_ref"]["lom_id"]) for t in report["tracks"]] == [
        ("audio", -1),
        ("master", -1000),
    ]
    assert report["meta"]["section"]["tempo"] == 90
    assert report["meta"]["section"]["end_beats"] == pytest.approx(3.0)
    written = json.loads(snapshot_out.read_text(encoding="utf-8"))
    assert schema_errors(SNAPSHOT_ID, written) == []
    assert report["meta"]["snapshot_hash"] == snapshot_hash(load_snapshot(snapshot_out))
    assert report["meta"]["snapshot_hash"] == snapshot_hash(
        synthetic_snapshot([kick], master=mix, tempo=90.0, length_seconds=2.0)
    )


def test_snapshot_matches_files_and_sets_the_tempo(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    kick, bass = _write(tmp_path / "kick.wav"), _write(tmp_path / "Bass.wav")
    snapshot = synthetic_snapshot([Path("Bass"), Path("Kick")], tempo=100.0, length_seconds=8.0)
    tracks = [
        t.model_copy(update={"track_ref": t.track_ref.model_copy(update={"lom_id": 7 + i})})
        for i, t in enumerate(snapshot.tracks)
    ]
    path = tmp_path / "live.json"
    path.write_text(
        snapshot.model_copy(update={"tracks": tracks}).model_dump_json(exclude_none=True),
        encoding="utf-8",
    )
    snapshot_out = tmp_path / "used.json"
    code, out, err = _run(capsys, kick, bass, "--snapshot", path, "--snapshot-out", snapshot_out)
    assert code == 0, err
    report = json.loads(out)
    assert [(t["track_ref"]["name"], t["track_ref"]["lom_id"]) for t in report["tracks"]] == [
        ("Kick", 8),
        ("Bass", 7),
    ]
    assert report["meta"]["section"]["tempo"] == 100
    assert report["meta"]["snapshot_hash"] == snapshot_hash(load_snapshot(path))
    assert load_snapshot(snapshot_out) == load_snapshot(path)


def test_files_of_different_lengths_are_cut_with_a_warning(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    code, out, err = _run(
        capsys, _write(tmp_path / "Long.wav", 2.0), _write(tmp_path / "Short.wav", 1.5)
    )
    assert code == 0
    assert json.loads(out)["meta"]["section"]["end_seconds"] == pytest.approx(1.5)
    assert "warning" in err and "Long.wav" in err and "Short.wav" not in err


# --- the reference (F5 Phase 6) ------------------------------------------------------------


def test_reference_sets_meta_and_validates(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    track = _write(tmp_path / "a.wav", seconds=2.0, channels=2)
    reference = _write(tmp_path / "ref.wav", seconds=3.0, rate=44_100, channels=2)
    code, out, err = _run(capsys, track, "--reference", reference)
    assert code == 0
    assert err == ""
    report = json.loads(out)
    assert schema_errors(MIX_REPORT_ID, report) == []
    assert report["meta"]["reference"]["path"] == str(reference)
    assert report["meta"]["reference"]["loudness_match_gain_db"] == pytest.approx(0.0, abs=0.1)


def test_unreadable_reference_exits_non_zero(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    code, out, err = _run(
        capsys, _write(tmp_path / "a.wav"), "--reference", tmp_path / "no-ref.wav"
    )
    assert code == 1
    assert out == ""
    assert "no-ref.wav" in err


def test_silent_reference_warns_and_leaves_meta_without_a_reference(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    silent = tmp_path / "silent.wav"
    sf.write(silent, np.zeros((RATE, 2)), RATE, subtype="FLOAT")  # pyright: ignore[reportUnknownMemberType]
    code, out, err = _run(capsys, _write(tmp_path / "a.wav"), "--reference", silent)
    assert code == 0
    report = json.loads(out)
    assert "reference" not in report["meta"]
    assert "warning" in err
    assert "silent.wav" in err
    assert not [f for f in report["findings"] if f["compare_to"]["kind"] == "reference"]


# --- errors ----------------------------------------------------------------------------------


def test_missing_file_exits_non_zero(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    code, out, err = _run(capsys, tmp_path / "nope.wav")
    assert code == 1
    assert out == ""
    assert "nope.wav" in err


def test_mismatched_sample_rates_exit_non_zero(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    code, out, err = _run(
        capsys, _write(tmp_path / "a.wav"), _write(tmp_path / "b.wav", rate=44_100)
    )
    assert code == 1
    assert out == ""
    assert "sample rate" in err


def test_unmatched_snapshot_track_exits_non_zero(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    snapshot = synthetic_snapshot([Path("Kick")], length_seconds=1.0)
    path = tmp_path / "live.json"
    path.write_text(snapshot.model_dump_json(exclude_none=True), encoding="utf-8")
    code, out, err = _run(capsys, _write(tmp_path / "Snare.wav"), "--snapshot", path)
    assert code == 1
    assert out == ""
    assert "Snare" in err and "Kick" in err


def test_bad_snapshot_file_exits_non_zero(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    path = tmp_path / "live.json"
    path.write_text("{}", encoding="utf-8")
    code, _, err = _run(capsys, _write(tmp_path / "Kick.wav"), "--snapshot", path)
    assert code == 1
    assert "live.json" in err


def test_tempo_with_a_snapshot_is_a_usage_error(tmp_path: Path) -> None:
    snapshot = tmp_path / "live.json"
    snapshot.write_text("{}", encoding="utf-8")
    with pytest.raises(SystemExit) as exit_info:
        main(["analyze", str(tmp_path / "a.wav"), "--snapshot", str(snapshot), "--tempo", "90"])
    assert exit_info.value.code == 2


@pytest.mark.parametrize(
    "argv",
    [
        [],
        ["analyze"],
        ["analyze", "a.wav", "--detail", "some"],
        ["analyze", "a.wav", "--tempo", "0"],
        ["analyze", "a.wav", "--tempo", "fast"],
    ],
)
def test_bad_arguments_are_usage_errors(argv: list[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(argv)
    assert exit_info.value.code == 2


# --- the installed script --------------------------------------------------------------------


def test_installed_script_prints_a_valid_report(tmp_path: Path) -> None:
    kick = _write(tmp_path / "Kick.wav")
    result = subprocess.run(
        [str(SCRIPT), "analyze", str(kick)], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr
    assert schema_errors(MIX_REPORT_ID, json.loads(result.stdout)) == []


def test_installed_script_exits_non_zero_on_error(tmp_path: Path) -> None:
    result = subprocess.run(
        [str(SCRIPT), "analyze", str(tmp_path / "nope.wav")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 1
    assert "nope.wav" in result.stderr


# --- speed (goals.md Non-Functional Requirements: recorded, not a gate) ----------------------


@pytest.mark.skipif(
    not os.environ.get("MIXCOMPANION_TIMING"), reason="set MIXCOMPANION_TIMING=1 to time 16 tracks"
)
def test_time_a_16_track_30_second_set(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    rng = np.random.default_rng(16)
    paths: list[Path] = []
    for i in range(16):
        path = tmp_path / f"track{i:02d}.wav"
        sf.write(path, 0.1 * rng.standard_normal((30 * RATE, 2)), RATE, subtype="FLOAT")  # pyright: ignore[reportUnknownMemberType]
        paths.append(path)
    start = time.perf_counter()
    code = main(["analyze", *(str(p) for p in paths), "--out", str(tmp_path / "report.json")])
    elapsed = time.perf_counter() - start
    assert code == 0
    with capsys.disabled():
        print(f"\n16 tracks x 30 s stereo at 48 kHz: {elapsed:.1f} s (target under 10 s)")


# --- one code path with the service (F6 plan.md Phase 2) -------------------------------------


def test_the_cli_and_analyze_files_share_one_code_path(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    import mixcompanion.cli as cli
    import mixcompanion.service.core as core

    calls: list[dict[str, Any]] = []
    real = core.run_analysis

    def spy(*args: Any, **kwargs: Any) -> Any:
        calls.append(kwargs)
        return real(*args, **kwargs)

    monkeypatch.setattr(cli, "run_analysis", spy)
    code, _, err = _run(capsys, _write(tmp_path / "Kick.wav"))
    assert code == 0, err
    assert len(calls) == 1


# --- the daemon on Windows (deferred; IMPLEMENTATION.md §3 F6) -------------------------------


@pytest.mark.parametrize("command", ["serve", "mcp"])
def test_the_daemon_commands_refuse_to_run_on_windows(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, command: str
) -> None:
    """The daemon's liveness check and detached start are POSIX-only, and on Windows
    `os.kill(pid, 0)` terminates the process it checks. Until that's fixed, both commands
    stop with a clear error before touching a lock or a process."""
    monkeypatch.setattr(cli, "DAEMON_SUPPORTED", False)
    assert main([command]) == 1
    assert capsys.readouterr().err == "error: the MCP daemon isn't supported on Windows yet\n"
