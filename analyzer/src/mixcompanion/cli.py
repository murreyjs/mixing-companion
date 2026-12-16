"""The `mixcompanion` command (F4 REQ-9, goals.md Decision 14).

    mixcompanion analyze FILE... [--snapshot PATH | --tempo BPM] [--master FILE] [--goal TEXT]
                         [--reference FILE] [--detail {summary,full}] [--out PATH]
                         [--snapshot-out PATH]

Prints the mix report as indented JSON, or writes it to `--out`. Warnings and errors go to
stderr. A reference without a measurable loudness (silent, or a silent mix) gets a warning and
no reference comparison. Exits 0 on success, 1 when the files, snapshot or reference can't be
analyzed, and 2 on a usage error.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from mixcompanion.audio import AudioError, read_set
from mixcompanion.relations.reference import measure_reference
from mixcompanion.report.build import build_report, report_json, trim_warnings
from mixcompanion.session.offline import (
    DEFAULT_TEMPO,
    OfflineError,
    load_snapshot,
    match_tracks,
    snapshot_json,
    synthetic_snapshot,
)


def _tempo(text: str) -> float:
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a number: {text!r}") from None
    if not value > 0:
        raise argparse.ArgumentTypeError(f"must be above 0: {text!r}")
    return value


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="mixcompanion", description="AI Mixing Companion.")
    commands = parser.add_subparsers(dest="command", required=True)
    analyze = commands.add_parser("analyze", help="measure audio files into a mix report")
    analyze.add_argument("files", nargs="+", type=Path, metavar="FILE", help="tracks to measure")
    analyze.add_argument("--snapshot", type=Path, help="Live snapshot to match the files to")
    analyze.add_argument("--master", type=Path, metavar="FILE", help="the master (mix) file")
    analyze.add_argument(
        "--tempo", type=_tempo, help=f"tempo without a snapshot (default {DEFAULT_TEMPO:g} BPM)"
    )
    analyze.add_argument(
        "--reference", type=Path, metavar="FILE", help="a reference mix to compare against"
    )
    analyze.add_argument("--goal", help="the mix goal, stored verbatim in the report")
    analyze.add_argument("--detail", choices=("summary", "full"), default="summary")
    analyze.add_argument("--out", type=Path, help="write the report here instead of stdout")
    analyze.add_argument("--snapshot-out", type=Path, help="write the snapshot used here")
    return parser


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _analyze(args: argparse.Namespace) -> None:
    files: list[Path] = args.files
    master: Path | None = args.master
    audio_set = read_set([*files, *([master] if master else [])])
    for warning in trim_warnings(audio_set):
        print(warning, file=sys.stderr)
    if args.snapshot is None:
        snapshot = synthetic_snapshot(
            files,
            master=master,
            tempo=args.tempo or DEFAULT_TEMPO,
            length_seconds=audio_set.frames / audio_set.sample_rate,
        )
    else:
        snapshot = load_snapshot(args.snapshot)
    tracks = match_tracks(files, snapshot, master=master)
    reference = None if args.reference is None else measure_reference(args.reference)
    report = build_report(
        list(zip(tracks, audio_set.audios, strict=True)),
        snapshot,
        goal=args.goal,
        detail=args.detail,
        reference=reference,
    )
    if reference is not None and report.meta.reference is None:
        print(
            f"warning: {reference.path}: no loudness to match (the reference or the mix is "
            "silent); no reference comparison",
            file=sys.stderr,
        )
    if args.snapshot_out is not None:
        _write(args.snapshot_out, snapshot_json(snapshot))
    text = report_json(report)
    if args.out is None:
        sys.stdout.write(text)
    else:
        _write(args.out, text)


def main(argv: Sequence[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    if args.snapshot is not None and args.tempo is not None:
        parser.error("--tempo can't be used with --snapshot (the snapshot sets the tempo)")
    try:
        _analyze(args)
    except (AudioError, OfflineError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
