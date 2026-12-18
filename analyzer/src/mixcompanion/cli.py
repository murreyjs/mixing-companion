"""The `mixcompanion` command (F4 REQ-9, goals.md Decision 14; F6 REQ-1).

    mixcompanion analyze FILE... [--snapshot PATH | --tempo BPM] [--master FILE] [--goal TEXT]
                         [--reference FILE] [--detail {summary,full}] [--out PATH]
                         [--snapshot-out PATH]
    mixcompanion serve [--port N] [--home PATH]
    mixcompanion mcp [--port N] [--home PATH]

`analyze` prints the mix report as indented JSON, or writes it to `--out`. Warnings and errors
go to stderr. A reference without a measurable loudness (silent, or a silent mix) gets a warning
and no reference comparison. Exits 0 on success, 1 when the files, snapshot or reference can't
be analyzed, and 2 on a usage error.

`serve` runs the daemon: the MCP server over streamable HTTP on 127.0.0.1 (port 47801 by
default, 0 for any free port), with its reports under `--home` (`$MIXCOMPANION_HOME`, or
`~/.mixcompanion`). It runs until stopped, and exits 1 if it can't start: a daemon is already
running for that home, or the port is taken.

`mcp` is the stdio shim that Claude Desktop launches: MCP over stdin and stdout, forwarded to
the daemon for `--home`. It starts the daemon, detached and on `--port`, if none is running.

On Windows, `serve` and `mcp` exit 1 with an error. The daemon's liveness check and detached
start are POSIX-only, and on Windows `os.kill(pid, 0)` terminates the process it checks. Windows
support is deferred (IMPLEMENTATION.md §3 F6).
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from mixcompanion.audio import AudioError
from mixcompanion.mcp_server.daemon import DEFAULT_PORT, DaemonError, serve
from mixcompanion.mcp_server.shim import run as run_shim
from mixcompanion.relations.reference import measure_reference
from mixcompanion.report.build import report_json
from mixcompanion.service.core import run_analysis
from mixcompanion.service.store import default_home
from mixcompanion.session.offline import DEFAULT_TEMPO, OfflineError, snapshot_json

# The daemon and the shim are POSIX-only for now (IMPLEMENTATION.md §3 F6).
DAEMON_SUPPORTED = sys.platform != "win32"


def _tempo(text: str) -> float:
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a number: {text!r}") from None
    if not value > 0:
        raise argparse.ArgumentTypeError(f"must be above 0: {text!r}")
    return value


def _port(text: str) -> int:
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a whole number: {text!r}") from None
    if not 0 <= value <= 65535:
        raise argparse.ArgumentTypeError(f"must be 0 to 65535: {text!r}")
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
    daemon = commands.add_parser("serve", help="run the MCP server (the daemon) on 127.0.0.1")
    shim = commands.add_parser("mcp", help="MCP over stdio, forwarded to the daemon")
    for command, port_help in [
        (daemon, f"port (default {DEFAULT_PORT}, 0: any)"),
        (shim, f"port to start the daemon on if none is running (default {DEFAULT_PORT})"),
    ]:
        command.add_argument("--port", type=_port, default=DEFAULT_PORT, help=port_help)
        command.add_argument(
            "--home", type=Path, help="data folder (default $MIXCOMPANION_HOME or ~/.mixcompanion)"
        )
    return parser


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _analyze(args: argparse.Namespace) -> None:
    reference = None if args.reference is None else measure_reference(args.reference)
    analysis = run_analysis(
        args.files,
        master=args.master,
        snapshot_path=args.snapshot,
        tempo=args.tempo,
        goal=args.goal,
        detail=args.detail,
        reference=reference,
    )
    for warning in analysis.warnings:
        print(warning, file=sys.stderr)
    report, snapshot = analysis.report, analysis.snapshot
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
    if args.command in ("mcp", "serve") and not DAEMON_SUPPORTED:
        print("error: the MCP daemon isn't supported on Windows yet", file=sys.stderr)
        return 1
    if args.command == "mcp":
        run_shim(args.home or default_home(), args.port)
        return 0
    if args.command == "serve":
        try:
            serve(args.home or default_home(), args.port)
        except DaemonError as error:
            print(f"error: {error}", file=sys.stderr)
            return 1
        return 0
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
