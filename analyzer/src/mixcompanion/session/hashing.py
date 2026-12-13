"""The snapshot hash in `meta.snapshot_hash` (F4 goals.md Decision 12).

`sha256:` plus the hex SHA-256 of the snapshot's canonical JSON, encoded as UTF-8. Canonical JSON
follows RFC 8785 for the values a snapshot holds: keys sorted, no whitespace, strings unescaped
beyond what JSON needs, and numbers in JavaScript form, so a whole-number float is written as an
integer (`120.0` as `120`, `-0.0` as `0`) and other floats in shortest round-trip form. NaN and
infinities are refused. The snapshot is dumped in JSON mode without absent (None) fields, so a
snapshot built in code and the same one read back from a file hash the same. The companion (F7)
and the MCP service (F6) must hash the same way.
"""

from __future__ import annotations

import hashlib
import json
import math
from typing import Any

from mixcompanion.contracts.generated.snapshot.v0.snapshot_schema import Snapshot

_SAFE_INTEGER = 2**53


def _normalize(value: Any) -> Any:
    if isinstance(value, float):
        if math.isfinite(value) and value.is_integer() and abs(value) < _SAFE_INTEGER:
            return int(value)
        return value
    if isinstance(value, dict):
        return {k: _normalize(v) for k, v in value.items()}  # pyright: ignore[reportUnknownVariableType]
    if isinstance(value, list):
        return [_normalize(v) for v in value]  # pyright: ignore[reportUnknownVariableType]
    return value


def canonical_json(value: Any) -> str:
    """Canonical JSON text of a JSON-mode value. Raises ValueError on NaN or infinity."""
    return json.dumps(
        _normalize(value),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )


def snapshot_hash(snapshot: Snapshot) -> str:
    data = snapshot.model_dump(mode="json", exclude_none=True)
    return "sha256:" + hashlib.sha256(canonical_json(data).encode("utf-8")).hexdigest()
