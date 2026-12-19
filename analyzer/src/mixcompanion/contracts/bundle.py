"""Bundles a contract schema into one self-contained document (F6, goals.md Decision 10).

The contracts in `schemas/` `$ref` each other across files (mcp -> mix-report -> snapshot). An
MCP client resolves `$ref`s only inside the one schema it's given, so each tool schema is
bundled before it's served:

- each definition it uses, directly or not, is copied into the root's `$defs` once. The root's
  own keep their names. Another file's are named `<that file's title>.<name>`, since files
  reuse names (mix-report and snapshot both define `Track`)
- a `$ref` to a whole file becomes `#/$defs/<that file's title>`, except a root that is only
  such a `$ref`, which takes the file's body in place (MCP needs an object schema at the root)
- the root's `$id` is dropped, so nothing resolves against the contract's URL

Two different definitions with one name are an error, never silently merged.

    python -m mixcompanion.contracts.bundle SCHEMAS_DIR OUT_DIR

writes every `SCHEMAS_DIR/mcp/<version>/*.schema.json` bundled to `OUT_DIR/mcp/<version>/`.
`tools/codegen.sh` runs it, so the bundled files are generated, never edited.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, cast

__all__ = ["bundle", "main"]

_DROPPED = ("$schema", "$id", "$defs")


def _load(path: Path) -> dict[str, Any]:
    return cast(dict[str, Any], json.loads(path.read_text(encoding="utf-8")))


class _Bundler:
    """Pulls each referenced definition in once, under a name unique to its file."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.defs: dict[str, Any] = {}
        self._documents: dict[Path, dict[str, Any]] = {}
        self._titles: dict[str, Path] = {}
        self._sources: dict[str, tuple[Path, str | None]] = {}
        """Where each definition came from: a file, and the name in its `$defs` (None for the
        whole file)."""

    def document(self, path: Path) -> dict[str, Any]:
        if path not in self._documents:
            self._documents[path] = _load(path)
        return self._documents[path]

    def title(self, path: Path) -> str:
        title = self.document(path).get("title")
        if not isinstance(title, str):
            raise ValueError(f"{path.name}: a schema referred to from another file needs a title")
        return title

    def prefix(self, path: Path) -> str:
        """`""` for the root's own definitions, `<title>.` for another file's."""
        if path == self.root:
            return ""
        title = self.title(path)
        if self._titles.setdefault(title, path) != path:
            raise ValueError(f"two different schemas titled {title!r}")
        return f"{title}."

    def add(self, name: str, source: tuple[Path, str | None], make: Callable[[], Any]) -> str:
        """`#/$defs/<name>`, adding the definition on first use. A placeholder goes in first, so
        a cycle ends here."""
        if self._sources.setdefault(name, source) != source:
            raise ValueError(f"two different definitions named {name!r}")
        if name not in self.defs:
            self.defs[name] = {}
            self.defs[name] = make()
        return f"#/$defs/{name}"

    def body(self, path: Path) -> dict[str, Any]:
        """The file's schema without its identity and definitions, refs rewritten."""
        rest = {k: v for k, v in self.document(path).items() if k not in _DROPPED}
        return cast(dict[str, Any], self.rewrite(rest, path))

    def ref(self, ref: str, path: Path) -> str:
        file, _, fragment = ref.partition("#")
        target = path if not file else (path.parent / file).resolve()
        if not fragment:
            if target == self.root:
                raise ValueError(f"can't bundle {ref!r}: the schema refers to itself")
            title = self.title(target)
            self.prefix(target)
            return self.add(title, (target, None), lambda: self.body(target))
        if not fragment.startswith("/$defs/") or "/" in fragment[len("/$defs/") :]:
            raise ValueError(f"can't bundle {ref!r}: only refs to $defs are supported")
        name = fragment[len("/$defs/") :]
        schema = self.document(target)["$defs"][name]
        return self.add(
            self.prefix(target) + name, (target, name), lambda: self.rewrite(schema, target)
        )

    def rewrite(self, node: Any, path: Path) -> Any:
        """`node`, from the file at `path`, with every `$ref` pointing into the bundle."""
        if isinstance(node, dict):
            items = cast(dict[str, Any], node).items()
            return {
                k: self.ref(v, path)
                if k == "$ref" and isinstance(v, str)
                else self.rewrite(v, path)
                for k, v in items
            }
        if isinstance(node, list):
            return [self.rewrite(item, path) for item in cast(list[Any], node)]
        return node


def bundle(path: Path) -> dict[str, Any]:
    """The schema at `path`, with every definition it uses, from any file, in its `$defs`."""
    path = path.resolve()
    bundler = _Bundler(path)
    root = bundler.document(path)
    rest = {k: v for k, v in root.items() if k not in _DROPPED}
    target = rest.get("$ref")
    if isinstance(target, str) and "#" not in target:
        # The whole schema is another file: take its body here.
        del rest["$ref"]
        result = {**bundler.body((path.parent / target).resolve()), **rest}
    else:
        result = cast(dict[str, Any], bundler.rewrite(rest, path))
    schema = {"$schema": root["$schema"], **result} if "$schema" in root else result
    if bundler.defs:
        schema["$defs"] = bundler.defs
    return schema


def main(argv: Sequence[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else list(argv)
    if len(args) != 2:
        print("usage: python -m mixcompanion.contracts.bundle SCHEMAS_DIR OUT_DIR", file=sys.stderr)
        return 2
    schemas, out = Path(args[0]), Path(args[1])
    for path in sorted(schemas.glob("mcp/*/*.schema.json")):
        target = out / path.relative_to(schemas)
        target.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps(bundle(path), indent=2, ensure_ascii=False) + "\n"
        target.write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
