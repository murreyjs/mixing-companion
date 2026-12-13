"""tools/gen_golden.py reproduces the committed golden audio (F4 goals.md Decision 9).

The generator is run as a script, not imported: tools/ isn't part of the analyzer package.
"""

import hashlib
import subprocess
import sys
from pathlib import Path

import numpy as np

from mixcompanion.audio import read_audio
from tests.golden.harness import AUDIO_DIR, CHECKSUMS, GOLDEN_DIR, REPO_ROOT

GENERATOR = REPO_ROOT / "tools" / "gen_golden.py"


def _run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(GENERATOR), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def _checksums(path: Path) -> dict[str, str]:
    entries: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        digest, name = line.split("  ", 1)
        entries[name] = digest
    return entries


def test_generator_reproduces_the_committed_checksums(tmp_path: Path) -> None:
    result = _run("--out", str(tmp_path))
    assert result.returncode == 0, result.stderr
    assert (tmp_path / "checksums.sha256").read_bytes() == CHECKSUMS.read_bytes()


def test_checksums_use_lf_and_forward_slashes(tmp_path: Path) -> None:
    # .gitattributes checks checksums.sha256 out with LF everywhere, Windows included,
    # so the generator must write LF and POSIX paths on every OS.
    result = _run("--out", str(tmp_path))
    assert result.returncode == 0, result.stderr
    written = (tmp_path / "checksums.sha256").read_bytes()
    assert b"\r" not in written
    assert b"\\" not in written


def test_check_mode_passes_on_the_committed_files() -> None:
    result = _run("--check")
    assert result.returncode == 0, result.stdout + result.stderr


def test_committed_audio_matches_the_checksums() -> None:
    expected = _checksums(CHECKSUMS)
    assert expected, "no golden audio listed"
    on_disk = {
        p.relative_to(GOLDEN_DIR).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(AUDIO_DIR.glob("*.wav"))
    }
    assert on_disk == expected


def test_golden_audio_is_float32_48k_and_in_range() -> None:
    for path in sorted(AUDIO_DIR.glob("*.wav")):
        audio = read_audio(path)
        assert audio.sample_rate == 48_000, path.name
        assert audio.channels in (1, 2), path.name
        assert np.all(np.isfinite(audio.samples)), path.name
        assert np.max(np.abs(audio.samples)) <= 1.0, path.name


def test_golden_folder_stays_small() -> None:
    total = sum(p.stat().st_size for p in AUDIO_DIR.glob("*.wav"))
    assert total < 10 * 1024 * 1024
