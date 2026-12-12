#!/usr/bin/env bash
# Runs clang-tidy (pinned) on the probe's own C++ sources and tests, using probe/.clang-tidy.
# Configures a single-architecture build in build/tidy for the compile database: the universal
# macOS build passes two -arch flags, which clang-tidy can't analyse. Needs uv and CMake.
#
# Set FETCHCONTENT_BASE_DIR to reuse a JUCE/Catch2/nlohmann_json download (for example
# probe/build/_deps). Only the <name>-src folders are reused: FetchContent also keeps its
# <name>-build folders there, and sharing those with another build breaks that build.
set -euo pipefail

CLANG_TIDY_VERSION="23.1.6"

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_root"

build_dir="${TIDY_BUILD_DIR:-build/tidy}"
[[ "$build_dir" == /* ]] || build_dir="$repo_root/$build_dir"

# Pin the FetchContent base to this build's own folder, which also resets a value an older
# version of this script left in the cache.
configure_args=(-S probe -B "$build_dir" -DCMAKE_BUILD_TYPE=Debug -DCMAKE_EXPORT_COMPILE_COMMANDS=ON
  "-DFETCHCONTENT_BASE_DIR=$build_dir/_deps")
if [[ "$(uname -s)" == "Darwin" ]]; then
  configure_args+=("-DCMAKE_OSX_ARCHITECTURES=$(uname -m)")
fi
for dep in juce catch2 nlohmann_json; do
  src="${FETCHCONTENT_BASE_DIR:-}/$dep-src"
  if [[ -n "${FETCHCONTENT_BASE_DIR:-}" && -d "$src" ]]; then
    upper="$(tr '[:lower:]' '[:upper:]' <<<"$dep")"
    configure_args+=("-DFETCHCONTENT_SOURCE_DIR_$upper=$src")
  fi
done
cmake "${configure_args[@]}" >/dev/null

files=()
while IFS= read -r f; do files+=("$f"); done < <(git ls-files --cached --others --exclude-standard \
  'probe/src/*.cpp' 'probe/tests/*.cpp' 'probe/harness/*.cpp')

# Catch2's test macros use __COUNTER__, which clang 23 reports under -Wpedantic as a C2y extension.
clang_tidy=(uvx -q --from "clang-tidy==$CLANG_TIDY_VERSION" clang-tidy --extra-arg=-Wno-c2y-extensions)
if [[ "$(uname -s)" == "Darwin" ]]; then
  # The PyPI clang-tidy isn't Apple's, so it doesn't find the SDK's C++ headers on its own.
  clang_tidy+=("--extra-arg=-isysroot$(xcrun --show-sdk-path)")
  # Newer SDKs (Xcode 26) mark libc++ extensions such as char_traits<unsigned char>, which
  # nlohmann/json uses, deprecated in a way upstream clang reports and Apple clang doesn't.
  # This hides libc++'s own deprecations only; the real builds still compile with warnings on.
  clang_tidy+=("--extra-arg=-D_LIBCPP_DISABLE_DEPRECATION_WARNINGS")
fi

"${clang_tidy[@]}" -p "$build_dir" --quiet "${files[@]}"
echo "check-tidy: ${#files[@]} files clean"
