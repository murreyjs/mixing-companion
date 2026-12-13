"""``mixcompanion-capture``: record every connected probe to aligned WAVs (F3; goals REQ-10).

Start the command, then press play in Live. It waits for probes, arms them, and records one loop
pass: from the first loop wrap to the next, so the pass is complete. With the loop off, use
``--seconds N`` to record N seconds after playback starts. It then disarms the probes and writes
one WAV per probe and the ``capture.json`` sidecar (see :mod:`mixcompanion.capture.writer`).

It never controls Live's transport (that's F8).
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

from mixcompanion.capture.align import AlignmentError, Mode, align
from mixcompanion.capture.server import DEFAULT_PORT, CaptureServer
from mixcompanion.capture.session import ProbeSession
from mixcompanion.capture.writer import write_capture

PROG = "mixcompanion-capture"
DESCRIPTION = (
    "Record every connected probe to aligned WAVs: one loop pass, or --seconds N with the loop off."
)
DEFAULT_SETTLE = 2.0
DEFAULT_TIMEOUT = 600.0
LOOP_WRAPS = 2  # first wrap starts the complete pass, the second ends it

log = logging.getLogger("mixcompanion.capture")


async def capture(
    server: CaptureServer,
    out_dir: Path,
    *,
    probes: int | None = None,
    settle: float = DEFAULT_SETTLE,
    seconds: float | None = None,
    offsets: Mapping[str, int] | None = None,
    timeout: float = DEFAULT_TIMEOUT,
) -> Path:
    """Records one capture from the probes connected to ``server``. Returns the sidecar path.

    Waits for ``probes`` probes, or, when it's None, for the first probe and then until no new
    probe has connected for ``settle`` seconds. Raises TimeoutError when ``timeout`` runs out and
    AlignmentError when the recording can't be aligned.
    """
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    offsets = dict(offsets or {})

    async def wait(predicate: Callable[[], bool], what: str) -> None:
        try:
            await server.wait_until(predicate, max(0.0, deadline - loop.time()))
        except TimeoutError as error:
            raise TimeoutError(f"timed out waiting for {what}") from error

    if probes is not None:
        await wait(lambda: len(server.connected_probes()) >= probes, f"{probes} probes")
    else:
        await wait(lambda: bool(server.connected_probes()), "probes")
        count = 0
        while count != len(server.connected_probes()):
            count = len(server.connected_probes())
            await asyncio.sleep(settle)
    sessions = dict(server.connected_probes())
    rates = {s.capture().sample_rate for s in sessions.values()}
    if len(rates) > 1:
        raise AlignmentError("sample_rate_mismatch", ", ".join(str(r) for r in sorted(rates)))
    sample_rate = rates.pop()
    log.info("capturing %d probe(s): %s", len(sessions), ", ".join(sessions))

    mode: Mode = "loop" if seconds is None else "span"
    length = None if seconds is None else round(seconds * sample_rate)
    await server.arm_all()
    try:
        if length is None:
            await wait(lambda: all(s.wraps >= LOOP_WRAPS for s in sessions.values()), "a loop pass")
        else:
            await wait(lambda: _covered(sessions, offsets, length), f"{seconds} s of playback")
    finally:
        await server.disarm_all()

    alignment = align(
        {probe_id: s.capture() for probe_id, s in sessions.items()},
        mode=mode,
        offsets=offsets,
        max_length=length,
    )
    stats = {probe_id: s.stats() for probe_id, s in sessions.items()}
    return write_capture(out_dir, alignment, mode=mode, stats=stats)


def _covered(sessions: Mapping[str, ProbeSession], offsets: Mapping[str, int], length: int) -> bool:
    """True once every probe has played ``length`` samples past the latest probe's start."""
    starts: list[int] = []
    ends: list[int] = []
    for probe_id, session in sessions.items():
        if session.first_playing_time is None or session.playing_end is None:
            return False
        offset = offsets.get(probe_id, 0)
        starts.append(max(session.first_playing_time, 0) - offset)
        ends.append(session.playing_end - offset)
    return min(ends) >= max(starts) + length


def _offset(text: str) -> tuple[str, int]:
    probe_id, sep, value = text.partition("=")
    if not sep or not probe_id:
        raise argparse.ArgumentTypeError(f"expected PROBE_ID=SAMPLES, got {text!r}")
    try:
        return probe_id, int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"SAMPLES must be a whole number, got {value!r}") from None


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog=PROG, description=DESCRIPTION)
    parser.add_argument("--out", type=Path, required=True, help="directory for WAVs and sidecar")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="TCP port on 127.0.0.1")
    parser.add_argument("--probes", type=int, help="wait for this many probes (default: settle)")
    parser.add_argument("--seconds", type=float, help="record N seconds instead of a loop pass")
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT, help="give up after N s")
    parser.add_argument(
        "--offset",
        type=_offset,
        action="append",
        default=[],
        metavar="PROBE_ID=SAMPLES",
        help="latency to remove from a probe, in samples (repeatable)",
    )
    args = parser.parse_args(argv)
    args.offsets = dict(args.offset)
    return args


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    async def run() -> Path:
        async with CaptureServer(port=args.port) as server:
            print(f"waiting for probes on {server.host}:{server.port}", file=sys.stderr)
            return await capture(
                server,
                args.out,
                probes=args.probes,
                seconds=args.seconds,
                offsets=args.offsets,
                timeout=args.timeout,
            )

    try:
        sidecar = asyncio.run(run())
    except (TimeoutError, AlignmentError, OSError) as error:
        print(f"{PROG}: {error}", file=sys.stderr)
        return 1
    print(f"wrote {sidecar}")
    return 0
