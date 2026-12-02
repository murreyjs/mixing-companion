# F1 Foundations Handoff

**Date:** 2026-12-02

---

## Active Branch & Last Commit

- Branch: `main`. F1 is finished, and there is no active feature branch.
- HEAD before this handoff: `ec0f609`, the merge of [PR #1](https://github.com/murreyjs/mixing-companion/pull/1) (`murreyjs/f1-foundations`, merge commit, branch deleted).
- Remote: `origin` is the public repo `murreyjs/mixing-companion`.

## Current Status

- F1 is complete. Every box in [goals.md](goals.md) and [plan.md](plan.md) is checked, and [completion-summary.md](completion-summary.md) is committed.
- The analyzer, companion and probe skeletons, `THIRD_PARTY.md` and its checker, and `.github/workflows/ci.yml` are all on `main`.
- Facts the next feature needs (details are in the completion summary and goals.md Decisions):
  - **CI isn't verified (Decision 15).** The workflow runs on pushes but nobody has checked a run, and red CI doesn't block a feature. Getting it green is due before F12 at the latest.
  - **TypeScript is pinned to 5.9 in `companion/` (Decision 14),** because 6.0 deprecates the ES5 target and 7.0 removes it. ADR-007 has a dated note for the F7 review.
  - **Node for Max in Live 11 runs Node 16.6.** Anything in `companion/src/link/` must run on it.
  - **The analyzer has no runtime dependencies yet.** Every dependency a feature adds needs a `THIRD_PARTY.md` row, or `tools/check_third_party.py` fails.
  - **`check-md`:** run it on `kb/` and on the files you change. `docs/ADR.md` and `docs/IMPLEMENTATION.md` already have 19 violations (bold lines used as headings) that predate F1.

## Tests State

All pass locally (macOS, Intel), as of `ec0f609`:

- **Analyzer:** 1 pytest test, 100% coverage. ruff and pyright (strict) are clean.
- **Companion:** 1 `node:test` test. Typecheck, eslint, build and `check:es5` pass.
- **Probe:** ctest 1/1 (bit-exact pass-through). pluginval at strictness 5 and `auval` pass. `tools/check-format.sh` passes.
- **Tools:** 10 pytest tests. `python3 tools/check_third_party.py` passes.

## Stash/Pending Edits

- None. The working tree is clean apart from this file, and there are no stashes.
- Local-only items that aren't part of the repo:
  - The `probe/build/` build folder (JUCE is already downloaded there, which saves about 80 s).
  - `MC Probe.component`, installed in `~/Library/Audio/Plug-Ins/Components`. Copy it there again after rebuilding the probe.
  - An old local branch, `add-leap`.

## Next Actions

1. In a new session, run `/leap-resume` to read this file. It's deleted once read.
2. Run `/leap-start` for **F2. Contracts v0** (`docs/IMPLEMENTATION.md` §3 and §4). Branch: `murreyjs/f2-contracts-v0`. Spec: the four contracts in §4 (mix report, probe protocol, device ↔ service with snapshot, MCP tools) as versioned JSON Schemas with examples. Pydantic and TS types are generated from them and never hand-edited (CLAUDE.md). "Done when": every fixture in `schemas/fixtures/valid` validates and every one in `invalid` is rejected, in Python, TypeScript and (for probe frames) C++, all from one `tests/contracts` run.
3. Questions for F2 planning:
   - Which codegen tools to use (pydantic from JSON Schema; TS types that also compile under the ES5 `[js]` target).
   - Which JSON Schema validator to use in each language.
   - How C++ reads the binary probe-frame fixtures without Catch2. Catch2 is planned for F3, so it could start in F2.
   - Each new dependency needs a `THIRD_PARTY.md` row.
