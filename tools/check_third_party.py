"""Checks that THIRD_PARTY.md lists every direct dependency (F1 Decision 12).

Reads the direct dependencies of each component from its manifest:

- analyzer: analyzer/pyproject.toml, [project].dependencies and every [dependency-groups] entry
- companion: companion/package.json, dependencies and devDependencies
- probe: probe/CMakeLists.txt, FetchContent_Declare names

A THIRD_PARTY.md row belongs to a component when its Component cell starts with that
component's name (e.g. "analyzer (dev)"). Each dependency must have a row for its component,
and each component row must match a dependency. Other rows (repo tools, CI tools) are free-form.

Usage: python3 tools/check_third_party.py [repo-root]
Standard library only. Exits 1 and prints the problems when the table is out of date.
"""

from __future__ import annotations

import json
import re
import sys
import tomllib
from pathlib import Path

COMPONENTS = ("analyzer", "companion", "probe")

_PEP508_NAME = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)")
_FETCHCONTENT = re.compile(r"FetchContent_Declare\(\s*([A-Za-z0-9_.+-]+)")
_LINK = re.compile(r"^\[([^\]]+)\]\([^)]*\)$")


def _normalize_python(name: str) -> str:
    """PEP 503 name normalization."""
    return re.sub(r"[-_.]+", "-", name).lower()


def _python_dependencies(pyproject: Path) -> set[str]:
    data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    specs: list[str] = list(data.get("project", {}).get("dependencies", []))
    for group in data.get("dependency-groups", {}).values():
        specs += [spec for spec in group if isinstance(spec, str)]  # skip include-group tables
    names: set[str] = set()
    for spec in specs:
        match = _PEP508_NAME.match(spec)
        if match:
            names.add(_normalize_python(match.group(1)))
    return names


def _npm_dependencies(package_json: Path) -> set[str]:
    data = json.loads(package_json.read_text(encoding="utf-8"))
    return {*data.get("dependencies", {}), *data.get("devDependencies", {})}


def _cmake_dependencies(cmakelists: Path) -> set[str]:
    return set(_FETCHCONTENT.findall(cmakelists.read_text(encoding="utf-8")))


_MANIFESTS = {
    "analyzer": ("analyzer/pyproject.toml", _python_dependencies),
    "companion": ("companion/package.json", _npm_dependencies),
    "probe": ("probe/CMakeLists.txt", _cmake_dependencies),
}


def _key(component: str, name: str) -> str:
    """How names compare: PEP 503 for Python, exact for npm and CMake."""
    return _normalize_python(name) if component == "analyzer" else name


def collect_dependencies(root: Path) -> dict[str, set[str]]:
    """Direct dependencies per component. A component without a manifest has none."""
    found: dict[str, set[str]] = {}
    for component, (relative, reader) in _MANIFESTS.items():
        path = root / relative
        found[component] = {_key(component, n) for n in reader(path)} if path.exists() else set()
    return found


def _cell_text(cell: str) -> str:
    cell = cell.strip()
    link = _LINK.match(cell)
    return (link.group(1) if link else cell).strip().strip("`")


def listed_rows(third_party_md: str) -> list[tuple[str, str]]:
    """(dependency, component) for each table row tied to a component."""
    rows: list[tuple[str, str]] = []
    for line in third_party_md.splitlines():
        if not line.startswith("|"):
            continue
        cells = line.strip().strip("|").split("|")
        if len(cells) < 2 or set(cells[0].strip()) <= {"-", ":"}:
            continue
        first_word = cells[1].strip().split(" ", 1)[0].strip("`").lower()
        if first_word in COMPONENTS:
            rows.append((_cell_text(cells[0]), first_word))
    return rows


def check(root: Path) -> list[str]:
    """Problems with root/THIRD_PARTY.md, or an empty list when it is complete."""
    dependencies = collect_dependencies(root)
    listed: dict[str, set[str]] = {component: set() for component in COMPONENTS}
    for name, component in listed_rows((root / "THIRD_PARTY.md").read_text(encoding="utf-8")):
        listed[component].add(_key(component, name))

    problems: list[str] = []
    for component in COMPONENTS:
        manifest = _MANIFESTS[component][0]
        for name in sorted(dependencies[component] - listed[component]):
            problems.append(f"{name}: {component} dependency in {manifest} is not listed")
        for name in sorted(listed[component] - dependencies[component]):
            problems.append(f"{name}: listed for {component}, but not a dependency in {manifest}")
    return problems


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    root = Path(args[0]) if args else Path(__file__).resolve().parents[1]
    problems = check(root)
    for problem in problems:
        print(f"THIRD_PARTY.md: {problem}", file=sys.stderr)
    if not problems:
        print("THIRD_PARTY.md lists every direct dependency")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
