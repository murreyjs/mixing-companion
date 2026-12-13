#!/usr/bin/env bash
# The capture end-to-end run (F3 Phase 5): two harness hosts stream to the capture CLI, and the
# captured WAVs must equal the played signal bit for bit. See capture_e2e.py.
#
#   tests/e2e/capture.sh [--harness PATH] [SCRIPT ...]
#
# Needs uv and a built ProbeHarness (cmake --build probe/build --target ProbeHarness).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
exec uv run --project analyzer python tests/e2e/capture_e2e.py "$@"
