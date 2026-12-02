"""Tests for tools/check_third_party.py: every direct dependency is in THIRD_PARTY.md."""

import json
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1]
REPO_ROOT = TOOLS.parent
sys.path.insert(0, str(TOOLS))

import check_third_party  # noqa: E402

PYPROJECT = """\
[project]
name = "mixcompanion"
dependencies = ["numpy>=2", "uvicorn[standard]~=0.30"]

[dependency-groups]
dev = ["pytest", "Pytest_Cov>=5", "ruff ; python_version >= '3.12'"]
"""

PACKAGE_JSON = {
    "name": "companion",
    "dependencies": {"ws": "^8"},
    "devDependencies": {"typescript": "~5.9.3", "@eslint/js": "^10"},
}

CMAKE = """\
include(FetchContent)
FetchContent_Declare(
    JUCE
    URL https://example.com/juce.tar.gz)
FetchContent_Declare(Catch2 GIT_REPOSITORY https://example.com/catch2.git GIT_TAG v3)
"""

ROWS = [
    ("numpy", "analyzer"),
    ("uvicorn", "analyzer"),
    ("pytest", "analyzer (dev)"),
    ("[pytest-cov](https://example.com)", "analyzer (dev)"),
    ("ruff", "analyzer (dev)"),
    ("[ws](https://example.com)", "companion"),
    ("typescript", "companion (dev)"),
    ("@eslint/js", "`companion` (dev)"),
    ("[JUCE](https://juce.com)", "probe"),
    ("Catch2", "probe (test)"),
    ("[LEAP](https://example.com)", "Repo-wide dev workflow (not shipped)"),
    ("pluginval", "CI test tool (not shipped)"),
]


def third_party(rows: list[tuple[str, str]]) -> str:
    lines = [
        "# Third-party dependencies",
        "",
        "| Dependency | Component | License | How it's used |",
        "| --- | --- | --- | --- |",
    ]
    lines += [f"| {name} | {component} | MIT | Used. |" for name, component in rows]
    return "\n".join(lines) + "\n"


def make_repo(
    root: Path,
    rows: list[tuple[str, str]] = ROWS,
    pyproject: str = PYPROJECT,
    package_json: dict[str, object] = PACKAGE_JSON,
    cmake: str = CMAKE,
) -> Path:
    (root / "analyzer").mkdir()
    (root / "analyzer" / "pyproject.toml").write_text(pyproject)
    (root / "companion").mkdir()
    (root / "companion" / "package.json").write_text(json.dumps(package_json))
    (root / "probe").mkdir()
    (root / "probe" / "CMakeLists.txt").write_text(cmake)
    (root / "THIRD_PARTY.md").write_text(third_party(rows))
    return root


def test_all_dependencies_listed_passes(tmp_path: Path) -> None:
    assert check_third_party.check(make_repo(tmp_path)) == []


def test_unlisted_python_dependency_fails(tmp_path: Path) -> None:
    rows = [r for r in ROWS if r[0] != "ruff"]
    problems = check_third_party.check(make_repo(tmp_path, rows=rows))
    assert len(problems) == 1
    assert "ruff" in problems[0]
    assert "analyzer" in problems[0]


def test_unlisted_npm_dependency_fails(tmp_path: Path) -> None:
    rows = [r for r in ROWS if r[0] != "@eslint/js"]
    problems = check_third_party.check(make_repo(tmp_path, rows=rows))
    assert len(problems) == 1
    assert "@eslint/js" in problems[0]
    assert "companion" in problems[0]


def test_unlisted_fetchcontent_dependency_fails(tmp_path: Path) -> None:
    rows = [r for r in ROWS if r[0] != "Catch2"]
    problems = check_third_party.check(make_repo(tmp_path, rows=rows))
    assert len(problems) == 1
    assert "Catch2" in problems[0]
    assert "probe" in problems[0]


def test_listed_but_removed_dependency_is_reported(tmp_path: Path) -> None:
    rows = [*ROWS, ("scipy", "analyzer")]
    problems = check_third_party.check(make_repo(tmp_path, rows=rows))
    assert len(problems) == 1
    assert "scipy" in problems[0]


def test_python_names_match_after_normalization(tmp_path: Path) -> None:
    # pyproject has "Pytest_Cov"; the table says "pytest-cov".
    assert check_third_party.check(make_repo(tmp_path)) == []


def test_dependency_in_wrong_component_fails(tmp_path: Path) -> None:
    rows = [("numpy", "companion") if r[0] == "numpy" else r for r in ROWS]
    problems = check_third_party.check(make_repo(tmp_path, rows=rows))
    assert any("numpy" in p and "analyzer" in p for p in problems)


def test_missing_manifest_is_skipped(tmp_path: Path) -> None:
    repo = make_repo(tmp_path, rows=[r for r in ROWS if not r[1].startswith("probe")])
    (repo / "probe" / "CMakeLists.txt").unlink()
    assert check_third_party.check(repo) == []


def test_main_exit_codes(tmp_path: Path) -> None:
    ok, bad = tmp_path / "ok", tmp_path / "bad"
    ok.mkdir()
    bad.mkdir()
    assert check_third_party.main([str(make_repo(ok))]) == 0
    assert check_third_party.main([str(make_repo(bad, rows=ROWS[1:]))]) == 1


def test_repo_third_party_is_complete() -> None:
    assert check_third_party.check(REPO_ROOT) == []
