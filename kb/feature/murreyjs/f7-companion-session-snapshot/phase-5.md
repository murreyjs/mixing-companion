# Phase 5: Observers, Patches and Probe Map

**Author:** Joseph Murrey<br>
**Date Started:** 2026-12-17<br>
**Status:** parked 2026-12-19: all four cycles committed, the 5d review and the plan's success criteria left (goals.md Decision 16)

---

## Phase Overview

The device sends a `snapshot_patch` per flush when the set changes, and a `probe_map` with tags and latency offsets. The plan's Phase 5 section is the spec. This document splits it into reviewable steps and records the choices the plan leaves open.

## Goals

- The steps below, each with its own RED and GREEN commit.

## Approach

Four TDD cycles. The first two are pure functions of snapshots, so the hard part (observers) builds on tested pieces:

1. **5a, the diff** (`src/lom/diff.ts`). `diff(old, new)` gives RFC 6902 `add`, `remove` and `replace`, with arrays diffed by position. A small test-only `applyPatch` (`test/helpers/json-patch.ts`) checks that each patch turns the old snapshot into the new one.
2. **5b, the probe map** (`src/lom/probes.ts`). `probeMap(snapshot, diagnostics)` gives the `probe_map` entries from a snapshot: the tag (Decision 2, with `D2.tag_fallback`) and the offset (Decision 5). The snapshot already holds each device's effective latency, so the map needs no Live reads.
3. **5c, value observers and the flush.** `observe` joins the `LiveApi` interface, `FakeLive` fires observers, and the `Scheduler` gets a delay. The device also logs rack probes to the Max console from here. The device observes parameter values, the set's tempo, time signature and loop, and each track's name, mute, solo, routing and group. A flush 100 ms after the first change re-reads what changed, diffs and sends one patch. It sends a new `probe_map` when the entries change. This cycle also has `D7.callback_rate`, `D7.flush_slow` and the diagnostics timer.
4. **5d, structural changes.** The device observes the track lists, each track's device list, each device's parameter list and latency, and racks' chains, their device lists and inner latencies. A track whose structure changes is re-read and its observers re-registered, in slices. A track list change re-reads everything. This cycle has the patch fixtures for every plan case.

### Key Technical Decisions

- **The reader registers observers as it reads.** `snapshot.ts` takes a `Watcher` (`src/lom/observe.ts`) that it calls in the same step that reads each object. A plain read passes a no-op watcher. Live can't change inside one `[js]` step, so an observer registered in the step that read its object misses nothing. A value callback still marks the value dirty only if it differs from the snapshot, which costs nothing and covers a value that moves back before the flush.
- **Observers live on objects, not paths.** In Max a `LiveAPI` follows its object by id, and `FakeLive` binds an observer to the node it found at registration, to match. An observer closure holds its place in the snapshot (track position, device, parameter). Any change that could move those places is structural, and re-registers the affected observers.
- **Registration callbacks are flagged.** Max fires `id`, then the property, straight away when an observer registers (`phase-3-results.md`, check 2). `MaxLiveApi.observe` drops the `id` callback and passes the value on with `registering` set, since it's inside the `property` assignment. The device ignores those, and they don't count toward `D7.callback_rate`.
- **Display strings at flush time.** A value callback records the value it carries. The flush calls `str_for_value` once per dirty parameter, on the observer's own object (Decision 7, refinement 2). The read-only wrapper covers the observer's `call` too.
- **Flush timing:** the first change after a flush schedules the next one 100 ms later. Changes in between join it. A flush that needs a structural re-read runs in slices and sends its patch when the read ends. Changes during it go to the next flush.
- **One parameter change gives one `replace` per changed field.** The diff is generic, so a value change gives two operations, one for `value` and one for `display`, and nothing else. The plan's "exactly one `replace`" is read as one parameter's fields only. Treating a parameter as one unit would need a special case in the diff and in the service's store.
- **Device names are observed.** Decision 7's list leaves them out, but renaming a device changes the snapshot. This adds one observer per device.
- **Renames update references.** A track's name also appears in `group_parent` and in `sends[].return_track`. After a track header changes, the flush rebuilds those references from the track refs.
- **Probes inside racks are logged, not mapped.** The rack walk that sums latencies checks each inner plug-in for a "Probe ID" parameter and posts a line to the Max console through a `log` callback. The probe map leaves them out, since the snapshot shows a rack as one device.
- **The tag rule** (Decision 2): a display string of only digits, at most 2²⁰ − 1, is the tag. Otherwise `D2.tag_fallback` fires, and the tag is `round(value × (2²⁰ − 1))` when the parameter's max is 1, or `round(value)` when it isn't.
- **`probe_map` on load is always sent**, even with no entries, right after the snapshot. Later ones are sent only when the entries change.
- **`D7.flush_slow`** measures a flush's own work: the sum of its slices, not the waits between them.
- **`D7.callback_rate`** counts callbacks in one-second windows of the scheduler's clock and fires when ten windows in a row each exceed 1,000.
- **Diagnostics timer:** when an entry has a pending count, `Diagnostics` schedules one `flush()` for the time its minute ends. Nothing runs when nothing is pending, so the fake scheduler can still drain.
- **Patch fixtures** go in `companion/fixtures/patches/<tree>/<case>.{patch,new}.json`. A case's base is its tree's expected snapshot, `companion/fixtures/lom/<tree>.expected.json`, so no case repeats it (chosen on 2026-12-18). The tests compare against them, and `UPDATE_PATCH_FIXTURES=1 npm test` rewrites them. Phase 6's Python store replays them. 5c writes the value and track-header cases, and 5d the structural ones.
- **Diffs by subtree:** a flush diffs only the parts it re-read (the set, or a dirty track) against the last sent copy, with each operation's path under that part. Cloning and diffing a whole 1 MB snapshot every 100 ms during automation would risk `D7.flush_slow`.

## Testing

See the plan's Phase 5 Testing section. 5a and 5b also test the diff and the tag rule directly: escaping `~` and `/`, arrays that grow and shrink, display strings and values of both ranges, and offsets after the Compressor and after a rack.

## Commits

- [x] 5a RED: `test(companion): add failing test cases for the snapshot diff (TDD RED)`
- [x] 5a GREEN: `feat(companion): diff snapshots into RFC 6902 patches (TDD GREEN)`
- [x] 5b RED: `test(companion): add failing test cases for the probe map (TDD RED)`
- [x] 5b GREEN: `feat(companion): build the probe map from a snapshot (TDD GREEN)`
- [x] 5c RED: `test(companion): add failing test cases for value observers and the flush (TDD RED)`
- [x] 5c GREEN: `feat(companion): observe values and flush patches (TDD GREEN)`
- [x] 5d RED: `test(companion): add failing test cases for structural changes (TDD RED)`
- [x] 5d GREEN: `feat(companion): re-read and re-observe on structural changes (TDD GREEN)`
