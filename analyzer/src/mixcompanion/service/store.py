"""The report store (F6 REQ-9, goals.md Decision 6).

Each report lives under `<home>/reports/<report_id>/`:

- `report.json`: the report with full detail
- `inputs.json`: what it was measured from, so F9's `remeasure` can re-run it
- `snapshot.json`: the snapshot object itself, which the validator checks suggestions against
- `mix.json`: the mix's integrated loudness, which `set_reference` matches the reference to

Every file is written to a temp file and renamed, and `report.json` is written last, so a report
is only there once all its files are. Reports are cached in memory and loaded from disk on a miss,
so a new store on the same folder (a restarted daemon) sees everything. Nothing is deleted.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from uuid import UUID

from mixcompanion.contracts.generated.mix_report.v0.mix_report_schema import GoalTarget, MixReport
from mixcompanion.contracts.generated.snapshot.v0.snapshot_schema import Snapshot
from mixcompanion.report.build import report_json
from mixcompanion.session.offline import snapshot_json

REPORT = "report.json"
INPUTS = "inputs.json"
SNAPSHOT = "snapshot.json"
MIX = "mix.json"


class ServiceError(Exception):
    """A tool call can't be served. The message says why and is shown to the user as is."""


def default_home() -> Path:
    """`$MIXCOMPANION_HOME`, or `~/.mixcompanion`."""
    home = os.environ.get("MIXCOMPANION_HOME")
    return Path(home) if home else Path.home() / ".mixcompanion"


@dataclass(frozen=True)
class ReferenceInput:
    """The reference file, and the part of it in seconds (None for the whole file)."""

    path: str
    section: tuple[float, float] | None = None


@dataclass(frozen=True)
class Inputs:
    """What a report was measured from. Paths are absolute, as the daemon received them."""

    paths: tuple[str, ...]
    master_path: str | None = None
    snapshot_path: str | None = None
    tempo: float | None = None
    goal: str | None = None
    goal_targets: tuple[GoalTarget, ...] = field(default=())
    reference: ReferenceInput | None = None

    def to_json(self) -> str:
        reference = None
        if self.reference is not None:
            section = None if self.reference.section is None else list(self.reference.section)
            reference = {"path": self.reference.path, "section": section}
        data = {
            "paths": list(self.paths),
            "master_path": self.master_path,
            "snapshot_path": self.snapshot_path,
            "tempo": self.tempo,
            "goal": self.goal,
            "goal_targets": [
                t.model_dump(mode="json", exclude_none=True) for t in self.goal_targets
            ],
            "reference": reference,
        }
        return json.dumps(data, indent=2, ensure_ascii=False) + "\n"

    @classmethod
    def from_json(cls, text: str | bytes) -> Inputs:
        data: dict[str, Any] = json.loads(text)
        reference = None
        if data["reference"] is not None:
            section = data["reference"]["section"]
            reference = ReferenceInput(
                path=data["reference"]["path"],
                section=None if section is None else (float(section[0]), float(section[1])),
            )
        return cls(
            paths=tuple(data["paths"]),
            master_path=data["master_path"],
            snapshot_path=data["snapshot_path"],
            tempo=data["tempo"],
            goal=data["goal"],
            goal_targets=tuple(GoalTarget.model_validate(t) for t in data["goal_targets"]),
            reference=reference,
        )


@dataclass(frozen=True)
class StoredReport:
    report: MixReport
    """With full detail."""
    inputs: Inputs
    snapshot: Snapshot
    mix_lufs: float | None
    """The mix's integrated loudness: the master track, or the tracks routed to Master summed."""


def _parse_id(report_id: UUID | str) -> UUID:
    if isinstance(report_id, UUID):
        return report_id
    try:
        return UUID(report_id)
    except ValueError:
        raise ServiceError(f"not a report id: {report_id!r}") from None


def _write_atomic(path: Path, text: str) -> None:
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(text, encoding="utf-8")
    temp.replace(path)


class ReportStore:
    def __init__(self, home: Path) -> None:
        self.home = home
        self._cache: dict[UUID, StoredReport] = {}
        self._latest: UUID | None = None

    @property
    def reports_dir(self) -> Path:
        return self.home / "reports"

    def put(
        self, report: MixReport, inputs: Inputs, snapshot: Snapshot, *, mix_lufs: float | None
    ) -> None:
        report_id = report.meta.report_id
        folder = self.reports_dir / str(report_id)
        folder.mkdir(parents=True, exist_ok=True)
        _write_atomic(folder / INPUTS, inputs.to_json())
        _write_atomic(folder / SNAPSHOT, snapshot_json(snapshot))
        _write_atomic(folder / MIX, json.dumps({"integrated_lufs": mix_lufs}) + "\n")
        _write_atomic(folder / REPORT, report_json(report))
        self._cache[report_id] = StoredReport(report, inputs, snapshot, mix_lufs)
        self._latest = report_id

    def get(self, report_id: UUID | str) -> StoredReport:
        uuid = _parse_id(report_id)
        cached = self._cache.get(uuid)
        if cached is not None:
            return cached
        folder = self.reports_dir / str(uuid)
        if not (folder / REPORT).is_file():
            raise ServiceError(f"no report with id {uuid}")
        stored = StoredReport(
            report=MixReport.model_validate_json((folder / REPORT).read_bytes()),
            inputs=Inputs.from_json((folder / INPUTS).read_bytes()),
            snapshot=Snapshot.model_validate_json((folder / SNAPSHOT).read_bytes()),
            mix_lufs=json.loads((folder / MIX).read_bytes())["integrated_lufs"],
        )
        self._cache[uuid] = stored
        return stored

    def latest(self) -> StoredReport | None:
        """The report put last by this store, or else the newest on disk by `created_at`."""
        if self._latest is not None:
            return self.get(self._latest)
        if not self.reports_dir.is_dir():
            return None
        newest: StoredReport | None = None
        for folder in sorted(self.reports_dir.iterdir()):
            if not (folder / REPORT).is_file():
                continue
            stored = self.get(folder.name)
            if newest is None or stored.report.meta.created_at > newest.report.meta.created_at:
                newest = stored
        return newest
