# Third-party dependencies

Every dependency, its license, and how it's used. Filled in as part of F1 (see `docs/IMPLEMENTATION.md` §3).

| Dependency | Component | License | How it's used |
| --- | --- | --- | --- |
| [LEAP](https://github.com/blunderstone/leap) | Repo-wide dev workflow (not shipped) | Apache-2.0. Copyright (c) 2026 Blunderstone LLC. LEAP™ is a Blunderstone LLC trademark. | Git submodule at `leap/`, tracking `main`. `tools/setup-leap.sh` links its agent skills into `.claude/commands/`. Its `kb/` templates shape `kb/`. |
