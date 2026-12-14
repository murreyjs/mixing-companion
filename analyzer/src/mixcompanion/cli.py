"""The `mixcompanion` command (F4 REQ-9, goals.md Decision 14).

    mixcompanion analyze FILE... [--snapshot PATH | --tempo BPM] [--master FILE] [--goal TEXT]
                         [--detail {summary,full}] [--out PATH] [--snapshot-out PATH]

Prints the mix report as indented JSON, or writes it to `--out`. Warnings and errors go to
stderr. Exits 0 on success, 1 when the files or snapshot can't be analyzed, and 2 on a usage
error.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from mixcompanion.audio import AudioError
from mixcompanion.report.build import report_json
from mixcompanion.service.core import run_analysis
from mixcompanion.session.offline import DEFAULT_TEMPO, OfflineError, snapshot_json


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
    analyze.add_argument("--goal", help="the mix goal, stored verbatim in the report")
    analyze.add_argument("--detail", choices=("summary", "full"), default="summary")
    analyze.add_argument("--out", type=Path, help="write the report here instead of stdout")
    analyze.add_argument("--snapshot-out", type=Path, help="write the snapshot used here")
    return parser


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _analyze(args: argparse.Namespace) -> None:
    analysis = run_analysis(
        args.files,
        master=args.master,
        snapshot_path=args.snapshot,
        tempo=args.tempo,
        goal=args.goal,
        detail=args.detail,
    )
    for warning in analysis.warnings:
        print(warning, file=sys.stderr)
    report, snapshot = analysis.report, analysis.snapshot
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
