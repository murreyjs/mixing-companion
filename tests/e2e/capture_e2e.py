"""End-to-end capture test: two harness hosts stream to the real capture CLI (F3 Phase 5).

For each play script in ``scripts/``:

1. writes a seeded test signal (stereo float32 WAV) that the harness plays by song position;
2. starts ``mixcompanion-capture`` on an ephemeral port, waiting for two probes;
3. starts two ``ProbeHarness`` processes on the same script, each hosting its own probe;
4. checks that both harnesses saw bit-exact pass-through, that the capture covers the expected
   song range with no gaps or losses, and that every probe's WAV equals the signal over that
   range bit for bit. Equal song ranges and equal samples mean the probes' offset is 0
   (goals Decision 6: 0 samples in the harness host).

Usage, from the repo root (the analyzer's environment has the CLI, numpy and soundfile):

  uv run --project analyzer python tests/e2e/capture_e2e.py [--harness PATH] [SCRIPT ...]

``--harness`` defaults to the first ProbeHarness build found under ``probe/build``.
Exit status: 0 when every scenario passes, 1 otherwise.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import IO, Any

import numpy as np
import soundfile as sf  # pyright: ignore[reportMissingTypeStubs]

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SCRIPTS = HERE / "scripts"
SEED = 20261212
PROBES = 2
CLI_TIMEOUT = 60.0  # seconds; each script plays for under 5 s
PORT_LINE = re.compile(r"waiting for probes on [^\s:]+:(\d+)")


@dataclass(frozen=True)
class Scenario:
    """How to capture a script, and the song range the capture must cover."""

    cli_args: list[str] = field(default_factory=list[str])
    start: int = 0
    length: int = 0


SCENARIOS = {
    # Loop mode: the second pass, 0..96000, holds the block-size changes, the prepareToPlay and
    # the 120 -> 97 BPM change, with Live 11's beat-derived time_in_samples.
    "loop-live": Scenario(start=0, length=96000),
    # --seconds mode over the first 2 s at 44.1 kHz, across the same kinds of change.
    "span-exact": Scenario(cli_args=["--seconds", "2"], start=0, length=88200),
}


def find_harness() -> Path | None:
    for path in sorted((ROOT / "probe" / "build").glob("ProbeHarness_artefacts/*/ProbeHarness*")):
        if path.is_file() and path.suffix in ("", ".exe"):
            return path
    return None


def write_signal(path: Path, script: dict[str, Any]) -> np.ndarray:
    """A seeded stereo signal long enough for every song position the script can reach."""
    frames = sum(int(segment["samples"]) for segment in script["segments"])
    rng = np.random.default_rng(SEED)
    signal = rng.uniform(-0.5, 0.5, size=(frames, 2)).astype(np.float32)
    sf.write(path, signal, int(script["sample_rate"]), subtype="FLOAT")
    return signal


def drain(stream: IO[str], sink: list[str]) -> threading.Thread:
    """Reads a child's output on a thread so the child never blocks on a full pipe."""

    def run() -> None:
        for line in stream:
            sink.append(line)

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    return thread


def start_cli(out_dir: Path, args: Sequence[str]) -> tuple[subprocess.Popen[str], int, list[str]]:
    """Starts the capture CLI and returns it with the port it listens on."""
    exe = shutil.which("mixcompanion-capture")
    if exe is None:
        raise RuntimeError("mixcompanion-capture not on PATH; use `uv run --project analyzer`")
    command = [exe, "--out", str(out_dir), "--port", "0", "--probes", str(PROBES)]
    command += ["--timeout", str(CLI_TIMEOUT), *args]
    cli = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    assert cli.stderr is not None
    lines: list[str] = []
    for line in cli.stderr:
        lines.append(line)
        if match := PORT_LINE.search(line):
            drain(cli.stderr, lines)
            return cli, int(match.group(1)), lines
    cli.wait()
    raise RuntimeError("capture CLI exited before listening:\n" + "".join(lines))


def wait_or_abort(cli: subprocess.Popen[str], harnesses: Sequence[subprocess.Popen[str]]) -> None:
    """Waits for the CLI, stopping it early if a harness fails, since it would only time out."""
    deadline = time.monotonic() + CLI_TIMEOUT + 30
    while cli.poll() is None and time.monotonic() < deadline:
        if any(process.poll() not in (None, 0) for process in harnesses):
            cli.kill()
            return
        time.sleep(0.1)


def check_capture(
    out_dir: Path, signal: np.ndarray, scenario: Scenario, sample_rate: float
) -> list[str]:
    """Everything wrong with the capture in ``out_dir``; empty when it's right."""
    problems: list[str] = []
    sidecar = json.loads((out_dir / "capture.json").read_text())
    expected = {"start_sample": scenario.start, "length": scenario.length}
    for key, value in expected.items():
        if sidecar[key] != value:
            problems.append(f"capture {key} is {sidecar[key]}, expected {value}")
    if sidecar["sample_rate"] != sample_rate:
        problems.append(f"capture sample_rate is {sidecar['sample_rate']}, expected {sample_rate}")
    if len(sidecar["probes"]) != PROBES:
        problems.append(f"capture has {len(sidecar['probes'])} probes, expected {PROBES}")

    reference = signal[scenario.start : scenario.start + scenario.length]
    for probe in sidecar["probes"]:
        name = probe["probe_instance_id"]
        for key in ("gaps", "sequence_gaps"):
            if probe[key]:
                problems.append(f"{name}: {key} {probe[key]}")
        if probe["dropped_frames"]:
            problems.append(f"{name}: dropped_frames {probe['dropped_frames']}")
        if probe["start_sample"] != scenario.start or probe["length"] != scenario.length:
            problems.append(f"{name}: range {probe['start_sample']}+{probe['length']}")
        audio, _ = sf.read(out_dir / probe["file"], dtype="float32", always_2d=True)
        if audio.shape != reference.shape:
            problems.append(f"{name}: WAV shape {audio.shape}, expected {reference.shape}")
        elif not np.array_equal(audio.view(np.uint32), reference.view(np.uint32)):
            mismatched = np.flatnonzero((audio != reference).any(axis=1))
            problems.append(f"{name}: {mismatched.size} samples differ, first at {mismatched[0]}")
    return problems


def run_scenario(harness: Path, script_path: Path) -> list[str]:
    name = script_path.stem
    scenario = SCENARIOS.get(name)
    if scenario is None:
        return [f"{name}: no scenario in capture_e2e.py for this script"]
    script = json.loads(script_path.read_text())

    with tempfile.TemporaryDirectory(prefix=f"mc-e2e-{name}-") as tmp:
        work = Path(tmp)
        signal_path = work / "signal.wav"
        signal = write_signal(signal_path, script)
        out_dir = work / "capture"

        cli, port, cli_log = start_cli(out_dir, scenario.cli_args)
        env = {**os.environ, "MC_PROBE_PORT": str(port)}
        command = [str(harness), "--script", str(script_path), "--signal", str(signal_path)]
        harnesses = [
            subprocess.Popen(
                command, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
            )
            for _ in range(PROBES)
        ]
        logs: list[list[str]] = []
        for process in harnesses:
            assert process.stdout is not None
            logs.append([])
            drain(process.stdout, logs[-1])

        problems: list[str] = []
        try:
            wait_or_abort(cli, harnesses)
            cli_code = cli.wait(timeout=CLI_TIMEOUT + 30)
            codes = [process.wait(timeout=30) for process in harnesses]
        finally:
            for process in [cli, *harnesses]:
                if process.poll() is None:
                    process.kill()
                    process.wait()

        if cli_code != 0:
            problems.append(f"capture CLI exited {cli_code}:\n" + "".join(cli_log))
        for index, code in enumerate(codes):
            if code != 0:
                problems.append(f"harness {index} exited {code}:\n" + "".join(logs[index]))
        if not problems:
            problems += check_capture(out_dir, signal, scenario, float(script["sample_rate"]))
        return [f"{name}: {problem}" for problem in problems]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="End-to-end capture test through the harness.")
    parser.add_argument("--harness", type=Path, help="ProbeHarness executable")
    parser.add_argument("scripts", nargs="*", type=Path, help="play scripts (default: all)")
    args = parser.parse_args(argv)

    harness = args.harness or find_harness()
    if harness is None or not harness.is_file():
        print("capture-e2e: ProbeHarness not found; build the probe or pass --harness")
        return 1
    scripts = args.scripts or sorted(SCRIPTS.glob("*.json"))

    failed = False
    for script_path in scripts:
        problems = run_scenario(harness, script_path)
        status = "FAIL" if problems else "ok"
        print(f"capture-e2e: {script_path.stem}: {status}", flush=True)
        for problem in problems:
            print(f"  {problem}")
        failed = failed or bool(problems)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
