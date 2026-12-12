#!/usr/bin/env bash
# Downloads a pinned pluginval release, checks its hash, and prints the path to the binary.
# Used locally and in CI (F1 Decision 6). Runs on macOS and on Windows under Git Bash.
#
# Usage: tools/fetch-pluginval.sh [dest-dir]   (default: build/tools/pluginval)
set -euo pipefail

VERSION="v1.0.4"
SHA256_MACOS="3c4c533bda0c5059eea3ddaea752d757ee2025041f0f47e6bcb0e87f6082b29f"
SHA256_WINDOWS="c08e61ce3b96db41636f8ec7e76f4c7e2c13ebdac7fa1b5a1f52b4f32ec715ab"

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
dest="${1:-$repo_root/build/tools/pluginval}/$VERSION"

case "$(uname -s)" in
  Darwin)
    asset="pluginval_macOS.zip"; sha="$SHA256_MACOS"
    binary="$dest/pluginval.app/Contents/MacOS/pluginval" ;;
  MINGW* | MSYS* | CYGWIN*)
    asset="pluginval_Windows.zip"; sha="$SHA256_WINDOWS"
    binary="$dest/pluginval.exe" ;;
  *)
    echo "fetch-pluginval: unsupported OS $(uname -s)" >&2; exit 1 ;;
esac

if [[ ! -x "$binary" ]]; then
  mkdir -p "$dest"
  zip="$dest/$asset"
  curl -fsSL -o "$zip" "https://github.com/Tracktion/pluginval/releases/download/$VERSION/$asset"

  if command -v sha256sum > /dev/null; then
    actual="$(sha256sum "$zip" | cut -d' ' -f1)"
  else
    actual="$(shasum -a 256 "$zip" | cut -d' ' -f1)"
  fi
  if [[ "$actual" != "$sha" ]]; then
    echo "fetch-pluginval: hash mismatch for $asset (got $actual)" >&2
    rm -f "$zip"; exit 1
  fi

  if command -v unzip > /dev/null; then
    unzip -q -o "$zip" -d "$dest"
  else
    # Newer Windows runners' Git Bash has no unzip; Windows' own tar.exe (bsdtar) reads zips.
    "$(cygpath "$SYSTEMROOT")/System32/tar.exe" -xf "$(cygpath -w "$zip")" -C "$(cygpath -w "$dest")"
  fi
  rm -f "$zip"
fi

echo "$binary"
