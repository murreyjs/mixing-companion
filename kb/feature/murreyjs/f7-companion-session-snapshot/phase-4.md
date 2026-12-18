# Phase 4: Read-only Wrapper, Fake LOM and Full Snapshot

**Author:** Joseph Murrey<br>
**Date Started:** 2026-12-16<br>
**Status:** completed

---

## Phase Overview

`src/lom/` reads a full snapshot that validates against snapshot 0.2.0, from fake LOM trees under Node. The plan's Phase 4 section is the spec. This document only splits it into reviewable steps.

## Goals

- The steps below, each with its own RED and GREEN commit.

## Approach

Two TDD cycles, so each GREEN stays reviewable:

1. **4a, the `diagnostic` contract.** Fixtures and a generated-type test first (RED), then `diagnostic.schema.json`, its place in `device-message`, and codegen (GREEN). §4.3 of `docs/IMPLEMENTATION.md` gets the new message in a doc commit.
2. **4b, the reader.** The Live API interface, the read-only wrapper, the fake LiveAPI, the fake trees and expected snapshots, the sliced reader, `src/lom/diagnostics.ts` and the `main.ts` entry point. Tests first (RED, with the fakes and fixtures, against `src/lom/` stubs that throw), then the code (GREEN).

### Key Technical Decisions

- **`diagnostic` fields:** `code` matches `^D[0-9]+\.[a-z0-9_]+$`, and `decision` is the decision's number. `observed` and `limit` are a number or a string, since a class name or a version is a string. The schema says so with `anyOf`, because Ajv's strict mode rejects a type list. `first_seen` and `last_seen` are RFC 3339 UTC times from the device's clock, to the second: the Python model writes fractions back as microseconds, so a millisecond time wouldn't round-trip byte for byte, and the one-a-minute limit doesn't need them.
- **A rack's `latency_samples` is its effective latency** (approved by the developer on 2026-12-16): the longest chain's total, by Decision 5's rule, not Live's own value for the rack, which is 0. The snapshot is what Claude and the validator read. The schema's description of the field changes to say so.
- **Live API interface:** `getChildren` returns the children's paths, and the reader works by path, never by id. `observe` joins the interface in Phase 5, which first uses it. `Diagnostics.flush()` exists now, and Phase 5 calls it on a timer.
- **Stubs in RED:** the 4b tests import modules that must exist for `tsc` to compile. The RED commit adds them with their final signatures, each throwing "not implemented", so the tests fail on behavior, not on compiling.

## Testing

See the plan's Phase 4 Testing section.

## Commits

- [x] 4a RED: `test(contracts): add failing test cases for the diagnostic message (TDD RED)`
- [x] 4a GREEN: `feat(contracts): add the diagnostic message to device-protocol 0.2.0 (TDD GREEN)`
- [x] 4b RED: `test(companion): add failing test cases for the read-only full snapshot (TDD RED)`
- [x] 4b GREEN: `feat(companion): read a full snapshot through a read-only Live API wrapper (TDD GREEN)`
- [x] Bundle check: `test(companion): run the lom bundle against stand-ins for Max's globals`
