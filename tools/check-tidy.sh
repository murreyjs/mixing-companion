#!/usr/bin/env bash
# Runs clang-tidy (pinned) on the probe's own C++ sources and tests, using probe/.clang-tidy.
# Configures a single-architecture build in build/tidy for the compile database: the universal
# macOS build passes two -arch flags, which clang-tidy can't analyse. Needs uv and CMake.
#
# Set FETCHCONTENT_BASE_DIR to reuse a JUCE/Catch2 download (for example probe/build/_deps).
set -euo pipefail

CLANG_TIDY_VERSION="23.1.6"

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_root"

build_dir="${TIDY_BUILD_DIR:-build/tidy}"

configure_args=(-S probe -B "$build_dir" -DCMAKE_BUILD_TYPE=Debug -DCMAKE_EXPORT_COMPILE_COMMANDS=ON)
if [[ "$(uname -s)" == "Darwin" ]]; then
  configure_args+=("-DCMAKE_OSX_ARCHITECTURES=$(uname -m)")
fi
if [[ -n "${FETCHCONTENT_BASE_DIR:-}" ]]; then
  configure_args+=("-DFETCHCONTENT_BASE_DIR=$FETCHCONTENT_BASE_DIR")
fi
cmake "${configure_args[@]}" >/dev/null

files=()
while IFS= read -r f; do files+=("$f"); done < <(git ls-files --cached --others --exclude-standard \
  'probe/src/*.cpp' 'probe/tests/*.cpp')

# Catch2's test macros use __COUNTER__, which clang 23 reports under -Wpedantic as a C2y extension.
clang_tidy=(uvx -q --from "clang-tidy==$CLANG_TIDY_VERSION" clang-tidy --extra-arg=-Wno-c2y-extensions)
if [[ "$(uname -s)" == "Darwin" ]]; then
  # The PyPI clang-tidy isn't Apple's, so it doesn't find the SDK's C++ headers on its own.
  clang_tidy+=("--extra-arg=-isysroot$(xcrun --show-sdk-path)")
fi

"${clang_tidy[@]}" -p "$build_dir" --quiet "${files[@]}"
echo "check-tidy: ${#files[@]} files clean"
