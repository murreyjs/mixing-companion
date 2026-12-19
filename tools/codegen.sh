#!/usr/bin/env bash
# Generates contract types from schemas/ (F2, goals.md Decisions 1 and 2).
#
#   tools/codegen.sh           regenerate the committed files
#   tools/codegen.sh --check   fail if the committed files differ from a fresh generation
#
# Python: datamodel-codegen -> analyzer/src/mixcompanion/contracts/generated/
#         (one module per schema: <contract>/<version>/<name>_schema.py, class = schema title),
#         plus bundled/mcp/<version>/*.schema.json: the MCP tool schemas made self-contained
#         by mixcompanion.contracts.bundle, which the MCP server serves (F6)
# TS:     json2ts -> companion/src/contracts/generated/ (type-only .d.ts files, plus index.d.ts
#         exporting each schema's title type)
#
# Needs the analyzer's uv environment and the companion's node_modules (npm ci).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY_OUT="analyzer/src/mixcompanion/contracts/generated"
TS_OUT="companion/src/contracts/generated"

CHECK=0
if [[ "${1:-}" == "--check" ]]; then
  CHECK=1
elif [[ $# -gt 0 ]]; then
  echo "usage: tools/codegen.sh [--check]" >&2
  exit 2
fi

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

cd "$ROOT"
SCHEMA_FILES=()
while IFS= read -r file; do SCHEMA_FILES+=("$file"); done \
  < <(find schemas -mindepth 3 -maxdepth 3 -name '*.schema.json' -not -path 'schemas/fixtures/*' | LC_ALL=C sort)

# Stage only the schema files: datamodel-codegen reads every .json file under its input.
for file in "${SCHEMA_FILES[@]}"; do
  mkdir -p "$WORK/schemas/$(dirname "${file#schemas/}")"
  cp "$file" "$WORK/schemas/${file#schemas/}"
done

# --- Python -------------------------------------------------------------------------------
RUFF_NO_CACHE=true uv run --project analyzer --quiet datamodel-codegen \
  --input "$WORK/schemas" \
  --input-file-type jsonschema \
  --output "$WORK/py" \
  --output-model-type pydantic_v2.BaseModel \
  --target-python-version 3.12 \
  --disable-timestamp \
  --field-constraints \
  --use-annotated \
  --use-standard-collections \
  --use-union-operator \
  --use-schema-description \
  --use-field-description \
  --use-double-quotes \
  --custom-file-header '# Generated from schemas/ by tools/codegen.sh. Do not edit.' \
  --formatters ruff-format ruff-check
printf '"""Generated from schemas/ by tools/codegen.sh. Do not edit."""\n' > "$WORK/py/__init__.py"
# The MCP tool schemas, bundled into self-contained documents for the MCP server (F6).
uv run --project analyzer --quiet python -m mixcompanion.contracts.bundle "$WORK/schemas" "$WORK/py/bundled"

# --- TypeScript ---------------------------------------------------------------------------
JSON2TS="$ROOT/companion/node_modules/.bin/json2ts"
mkdir -p "$WORK/ts"
{
  echo "// Generated from schemas/ by tools/codegen.sh. Do not edit."
} > "$WORK/ts/index.d.ts"
for file in "${SCHEMA_FILES[@]}"; do
  rel="${file#schemas/}"
  out="$WORK/ts/${rel%.json}.d.ts"
  mkdir -p "$(dirname "$out")"
  # --cwd makes relative $refs resolve against the schema's own folder, never over the network.
  (cd "$(dirname "$file")" && "$JSON2TS" --input "$(basename "$file")" --output "$out" \
    --cwd . --unreachableDefinitions false)
  title="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["title"])' "$file")"
  echo "export type { $title } from \"./${rel%.json}\";" >> "$WORK/ts/index.d.ts"
done

# --- Install or compare -------------------------------------------------------------------
if [[ $CHECK -eq 1 ]]; then
  status=0
  diff -r -x __pycache__ "$WORK/py" "$PY_OUT" || status=1
  diff -r "$WORK/ts" "$TS_OUT" || status=1
  if [[ $status -ne 0 ]]; then
    echo "Generated contract code is stale. Run tools/codegen.sh and commit the result." >&2
    exit 1
  fi
  echo "Generated contract code is up to date."
else
  rm -rf "$PY_OUT" "$TS_OUT"
  mkdir -p "$(dirname "$PY_OUT")" "$(dirname "$TS_OUT")"
  cp -R "$WORK/py" "$PY_OUT"
  cp -R "$WORK/ts" "$TS_OUT"
  echo "Wrote $PY_OUT and $TS_OUT."
fi
