#!/usr/bin/env bash
# The one contracts run (F2, docs/IMPLEMENTATION.md §3 and §5 "Contracts").
#
#   tests/contracts/run.sh
#
# Runs every step below and fails if any of them fails:
#   1. codegen drift check    tools/codegen.sh --check
#   2. frame fixture drift    tools/gen_probe_fixtures.py --check
#   3. Python                 analyzer: pytest tests/contracts (JSON fixtures, probe frames)
#   4. TypeScript             companion: node:test over test/contracts (JSON fixtures)
#   5. C++                    probe: contract tests only (PROBE_BUILD_PLUGIN=OFF), no JUCE
#
# Needs uv, Node with the companion's node_modules (npm ci), CMake 3.22+ and a C++20 compiler.
# The C++ build goes to build/contracts/ at the repo root; set CONTRACTS_BUILD_DIR to move it.
# Set FETCHCONTENT_BASE_DIR to reuse a Catch2 and nlohmann/json download cache (as CI does).
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
BUILD_DIR="${CONTRACTS_BUILD_DIR:-$ROOT/build/contracts}"
cd "$ROOT" || exit 1

# A bare --parallel means unbounded `make -j` with the Makefile generator, so give it a number.
JOBS="${CMAKE_BUILD_PARALLEL_LEVEL:-$(getconf _NPROCESSORS_ONLN 2>/dev/null || echo 4)}"

FAILED=()

step() {
  local name="$1"
  shift
  echo
  echo "==> $name"
  if "$@"; then
    echo "--> $name: ok"
  else
    echo "--> $name: FAILED" >&2
    FAILED+=("$name")
  fi
}

python_tests() {
  # The coverage floor is for the full suite, so it's off for this subset.
  (cd analyzer && uv run pytest tests/contracts --no-cov -q)
}

typescript_tests() {
  (cd companion && npx tsc -p tsconfig.json && node --test "build/test/test/contracts/**/*.test.js")
}

cpp_tests() {
  local args=(-DPROBE_BUILD_PLUGIN=OFF -DCMAKE_BUILD_TYPE=Release)
  if [[ -n "${FETCHCONTENT_BASE_DIR:-}" ]]; then
    args+=("-DFETCHCONTENT_BASE_DIR=$FETCHCONTENT_BASE_DIR")
  fi
  cmake -S probe -B "$BUILD_DIR" "${args[@]}" \
    && cmake --build "$BUILD_DIR" --config Release --parallel "$JOBS" \
    && ctest --test-dir "$BUILD_DIR" -C Release --output-on-failure
}

step "codegen drift" tools/codegen.sh --check
step "probe frame fixture drift" python3 tools/gen_probe_fixtures.py --check
step "Python contract tests" python_tests
step "TypeScript contract tests" typescript_tests
step "C++ contract tests" cpp_tests

echo
if [[ ${#FAILED[@]} -gt 0 ]]; then
  echo "Contract run FAILED: ${FAILED[*]}" >&2
  exit 1
fi
echo "Contract run passed: Python, TypeScript and C++."
