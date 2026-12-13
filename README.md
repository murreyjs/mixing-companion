# Mixing Companion

An AI mixing advisor for Ableton Live. It measures what the audio is doing, reads the session read-only, and answers prose goals ("make the drums punchy") with specific suggestions. Each suggestion cites a measured finding. It advises; it never changes your set.

**Measure, then reason:** a deterministic DSP layer turns audio into a mix report of numbered findings. The LLM sees only that report, the session snapshot and your goal. It never sees raw audio.

Targets Ableton Live 11 Suite with its bundled Max 8 ([ADR-007](docs/ADR.md#adr-007-live-version-floor-for-v1)).

## Components

| Path | Component | Stack |
| --- | --- | --- |
| [`probe/`](probe/) | Pass-through probe plug-in on each measured track; streams time-stamped audio to the service | C++20, JUCE 8, CMake (VST3 + AU) |
| [`companion/`](companion/) | Max for Live device on master; reads the session via the Live API, runs play / stop / set loop | Max for Live, TypeScript (compiled to ES5 for `[js]`, plus Node for Max) |
| [`analyzer/`](analyzer/) | Local service: capture, measurement, mix report, validator, MCP server | Python 3.12+, uv |
| [`schemas/`](schemas/) | Versioned contracts shared by every component (source of truth) | JSON Schema 2020-12 |
| [`tests/`](tests/) | Cross-component tests: golden, faults, contracts, e2e, live, advice-eval | |
| [`tools/`](tools/) | Codegen, fixture generators, license audit | |

## Setup

```sh
git clone --recurse-submodules https://github.com/murreyjs/mixing-companion.git
tools/setup-leap.sh            # leap/ to latest main, LEAP skills, kb/
tools/setup-leap.sh --pinned   # or: use the leap commit this repo records
```

The script is safe to rerun. It links the [LEAP](https://github.com/blunderstone/leap) workflow skills (`/leap-start`, `/leap-dev`, ...) into `.claude/commands/` for Claude Code. LEAP's Markdown linter is optional: `uvx --from ./leap/check-md check-md kb/`.

## Build, test and CI

[GitHub Actions](.github/workflows/ci.yml) runs every check on each push and pull request:

| Job | Runners | Checks |
| --- | --- | --- |
| analyzer | Ubuntu, macOS, Windows | ruff (lint and format), pyright, pytest with coverage |
| companion | Ubuntu | typecheck, eslint, build, ES5 check on the `[js]` bundle, `node:test` |
| probe | macOS, Windows | CMake build, bit-exact pass-through test, pluginval at strictness 5 (VST3; plus AU and universal-binary checks on macOS) |
| contracts | Ubuntu | `tests/contracts/run.sh`: codegen and fixture drift, and every schema fixture in Python, TypeScript and C++ |
| clang-format | Ubuntu | `tools/check-format.sh` |

To run the same checks locally, follow each component's README: [analyzer](analyzer/README.md), [companion](companion/README.md), [probe](probe/README.md). `tools/check-format.sh` needs only uv.

The contracts run is `tests/contracts/run.sh`. It needs uv, Node and CMake; [docs/contracts](docs/contracts/README.md) explains the schemas, fixtures and codegen.

## Docs

- [Implementation Guide](docs/IMPLEMENTATION.md): the source of truth. It has the feature order (F1–F12), contracts and test strategy.
- [ADRs](docs/ADR.md): why the architecture looks the way it does
- [PRD](docs/PRD.md): original requirements. Parts are superseded; see IMPLEMENTATION.md §7.

If the docs conflict, Implementation Guide beats ADR, which beats PRD.

## Status

Done so far:

- **F1. Foundations:** build, lint and test paths for all three components, CI, and `THIRD_PARTY.md`.
- **F2. Contracts v0:** versioned JSON Schemas for every contract, shared fixtures checked in Python, TypeScript and C++, generated types and the probe frame codecs ([docs/contracts](docs/contracts/README.md)).
- **F3. Probe raw-mode capture:** probes on several tracks in Live stream time-stamped audio to `mixcompanion-capture`, which writes aligned WAVs ([probe](probe/README.md), [analyzer](analyzer/README.md#capture-f3)). A harness host test covers the path in CI.

Next up is **F4. Per-track measurements**. The full feature order is in [IMPLEMENTATION.md §3](docs/IMPLEMENTATION.md#3-ordered-feature-list).
