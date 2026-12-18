#!/usr/bin/env bash
# Runs MCP Inspector's CLI mode against the daemon and calls every F6 tool (F6 plan.md Phase 4).
#
#   tools/inspect_mcp.sh
#
# Starts `mixcompanion serve` on a free port with a temp home that holds the F6 fixture report,
# then runs, through the Inspector:
#   tools/list, prompts/list, prompts/get advice_rules,
#   analyze_files (golden audio), get_report, set_reference, validate_suggestions (fixture report)
# Each step must exit 0, and each tool call must come back without isError. The daemon is
# stopped and the temp home removed on exit.
#
# Needs uv and Node (npx). The Inspector is fetched by npx, pinned below, and isn't added to any
# lock file (goals.md Decision 9).
set -euo pipefail

INSPECTOR="@modelcontextprotocol/inspector@2.19.0"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
GOLDEN="$ROOT/tests/golden/audio"
HOME_DIR="$(mktemp -d)"
LOG="$HOME_DIR/serve.log"
PID=""

cleanup() {
  if [[ -n "$PID" ]] && kill -0 "$PID" 2>/dev/null; then
    kill -TERM "$PID"
    wait "$PID" 2>/dev/null || true
  fi
  rm -rf "$HOME_DIR"
}
trap cleanup EXIT

cd "$ROOT/analyzer"

# The fixture report has findings, so validate_suggestions has something to check against.
FIXTURE_ID="$(uv run --quiet python -c '
import sys
from pathlib import Path
from tests.mcp.support import store_f6_fixture
print(store_f6_fixture(Path(sys.argv[1])))
' "$HOME_DIR")"

uv run --quiet mixcompanion serve --port 0 --home "$HOME_DIR" >"$LOG" 2>&1 &
PID=$!

PORT=""
for _ in $(seq 1 100); do
  if ! kill -0 "$PID" 2>/dev/null; then
    echo "mixcompanion serve exited:" >&2
    cat "$LOG" >&2
    exit 1
  fi
  if [[ -f "$HOME_DIR/daemon.json" ]]; then
    PORT="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["port"])' \
      "$HOME_DIR/daemon.json")"
    if curl -fsS "http://127.0.0.1:$PORT/health" >/dev/null 2>&1; then
      break
    fi
  fi
  sleep 0.2
done
if [[ -z "$PORT" ]]; then
  echo "mixcompanion serve didn't start in time" >&2
  exit 1
fi
URL="http://127.0.0.1:$PORT/mcp"
echo "daemon on $URL (home $HOME_DIR)"

STEP_OUTPUT=""

# Runs one Inspector call. Fails on a non-zero exit, or on a tool result with isError.
inspect() {
  local name="$1"
  shift
  # stdout is the JSON result. stderr carries notes, such as schema portability warnings.
  if ! STEP_OUTPUT="$(npx -y --quiet "$INSPECTOR" --cli "$URL" --transport http "$@" \
    2>"$HOME_DIR/inspector.err")"; then
    echo "FAIL $name" >&2
    cat "$HOME_DIR/inspector.err" >&2
    echo "$STEP_OUTPUT" >&2
    exit 1
  fi
  if ! python3 -c '
import json, sys
data = json.loads(sys.stdin.read())
sys.exit(1 if isinstance(data, dict) and data.get("isError") else 0)
' <<<"$STEP_OUTPUT"; then
    echo "FAIL $name (tool error or output that isn't JSON)" >&2
    echo "$STEP_OUTPUT" >&2
    exit 1
  fi
  echo "ok   $name"
}

json_field() {
  python3 -c '
import json, sys
data = json.loads(sys.stdin.read())
for key in sys.argv[1:]:
    data = data[int(key)] if isinstance(data, list) else data[key]
print(data)
' "$@" <<<"$STEP_OUTPUT"
}

inspect "tools/list" --method tools/list
TOOLS="$(python3 -c '
import json, sys
print(" ".join(sorted(t["name"] for t in json.loads(sys.stdin.read())["tools"])))
' <<<"$STEP_OUTPUT")"
if [[ "$TOOLS" != "analyze_files get_report set_reference validate_suggestions" ]]; then
  echo "FAIL tools/list: unexpected tools: $TOOLS" >&2
  exit 1
fi

inspect "prompts/list" --method prompts/list
inspect "prompts/get advice_rules" --method prompts/get --prompt-name advice_rules

inspect "tools/call analyze_files" --method tools/call --tool-name analyze_files \
  --tool-arg "paths=[\"$GOLDEN/drum_hits_soft.wav\", \"$GOLDEN/drum_hits_strong.wav\"]"
REPORT_ID="$(json_field structuredContent meta report_id)"

inspect "tools/call get_report" --method tools/call --tool-name get_report \
  --tool-arg "report_id=$REPORT_ID" detail=full

inspect "tools/call set_reference" --method tools/call --tool-name set_reference \
  --tool-arg "path=$GOLDEN/drum_pattern_noise.wav"

SUGGESTION='{"finding_ids": ["f3"], "track": "Kick", "device": "EQ Eight",
  "parameter": "1 Gain A", "change": "Cut band 1 by 3 dB", "rationale": "f3",
  "value": {"amount": -3.0, "unit": "dB", "relative": true}}'
inspect "tools/call validate_suggestions" --method tools/call --tool-name validate_suggestions \
  --tool-arg "report_id=$FIXTURE_ID" "suggestions=[$SUGGESTION]"
STATUS="$(json_field structuredContent results 0 status 2>/dev/null || true)"
if [[ "$STATUS" != "accepted" ]]; then
  echo "FAIL validate_suggestions: expected the suggestion accepted, got: $STATUS" >&2
  echo "$STEP_OUTPUT" >&2
  exit 1
fi

echo "MCP Inspector: every F6 tool and the prompt passed."
