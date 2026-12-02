#!/usr/bin/env bash
# Checks C++ formatting in probe/ against probe/.clang-format with a pinned clang-format.
# Pass --fix to rewrite files instead of checking. Needs uv.
set -euo pipefail

CLANG_FORMAT_VERSION="23.1.5"

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_root"

files=()
while IFS= read -r f; do files+=("$f"); done < <(git ls-files --cached --others --exclude-standard \
  'probe/*.cpp' 'probe/*.h')

if [[ ${#files[@]} -eq 0 ]]; then
  echo "check-format: no C++ files"; exit 0
fi

clang_format=(uvx -q --from "clang-format==$CLANG_FORMAT_VERSION" clang-format)

if [[ "${1:-}" == "--fix" ]]; then
  "${clang_format[@]}" -i "${files[@]}"
else
  "${clang_format[@]}" --dry-run -Werror "${files[@]}"
  echo "check-format: ${#files[@]} files formatted"
fi
