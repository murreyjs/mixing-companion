// Snapshot diffs (F7 goals.md Decision 7, plan Phase 5): RFC 6902 add, remove and replace,
// objects by key and arrays by position.
import assert from "node:assert/strict";
import { test } from "node:test";

import type { Snapshot } from "../../src/contracts";
import { diff, escapeToken } from "../../src/lom/diff";
import { loadExpected } from "../fakes/fake-live";
import { applyPatch } from "../helpers/json-patch";
import { JSON_PATCH_SCHEMA, SNAPSHOT_SCHEMA, schemaErrors } from "../helpers/schemas";

function smallMixed(): Snapshot {
  return loadExpected("small-mixed") as Snapshot;
}

/** The item at index, or a failed assertion. */
function at<T>(list: T[], index: number): T {
  const item = list[index];
  assert.ok(item !== undefined, `no item ${String(index)}`);
  return item;
}

function copy<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T;
}

/** Diffs, checks the patch's shape, and checks that it turns before into after. */
function roundTrip(before: unknown, after: unknown): ReturnType<typeof diff> {
  const operations = diff(before, after);
  assert.deepEqual(schemaErrors(JSON_PATCH_SCHEMA, operations), []);
  assert.deepEqual(applyPatch(before, operations), after);
  return operations;
}

test("equal documents give an empty patch", () => {
  assert.deepEqual(diff(smallMixed(), smallMixed()), []);
});

test("a changed scalar gives one replace at its pointer", () => {
  assert.deepEqual(roundTrip({ a: { b: 1, c: "x" } }, { a: { b: 2, c: "x" } }), [
    { op: "replace", path: "/a/b", value: 2 },
  ]);
});

test("added and removed keys give add and remove", () => {
  const operations = roundTrip({ keep: 1, gone: true }, { keep: 1, fresh: { x: 1 } });
  assert.deepEqual(
    [...operations].sort((p, q) => p.path.localeCompare(q.path)),
    [
      { op: "add", path: "/fresh", value: { x: 1 } },
      { op: "remove", path: "/gone" },
    ],
  );
});

test("a growing array adds at the new positions, in order", () => {
  assert.deepEqual(roundTrip({ list: [1, 2] }, { list: [1, 2, 3, 4] }), [
    { op: "add", path: "/list/2", value: 3 },
    { op: "add", path: "/list/3", value: 4 },
  ]);
});

test("a shrinking array removes from the end, highest index first", () => {
  assert.deepEqual(roundTrip({ list: [1, 2, 3, 4] }, { list: [1, 2] }), [
    { op: "remove", path: "/list/3" },
    { op: "remove", path: "/list/2" },
  ]);
});

test("arrays are diffed by position, so removing from the middle gives replaces", () => {
  const operations = roundTrip({ list: ["a", "b", "c"] }, { list: ["a", "c"] });
  assert.deepEqual(operations, [
    { op: "replace", path: "/list/1", value: "c" },
    { op: "remove", path: "/list/2" },
  ]);
});

test("a value that changes type is replaced whole", () => {
  assert.deepEqual(roundTrip({ v: { x: 1 } }, { v: [1] }), [{ op: "replace", path: "/v", value: [1] }]);
  assert.deepEqual(roundTrip({ v: [1] }, { v: null }), [{ op: "replace", path: "/v", value: null }]);
  assert.deepEqual(roundTrip({ v: 1 }, { v: "1" }), [{ op: "replace", path: "/v", value: "1" }]);
});

test("a different root is replaced at the empty pointer", () => {
  assert.deepEqual(roundTrip(1, 2), [{ op: "replace", path: "", value: 2 }]);
});

test("keys are escaped as RFC 6901 tokens", () => {
  assert.equal(escapeToken("a/b"), "a~1b");
  assert.equal(escapeToken("m~n"), "m~0n");
  assert.equal(escapeToken("~/"), "~0~1");
  assert.equal(escapeToken("plain"), "plain");
  assert.deepEqual(roundTrip({ "a/b": 1, "m~n": 1 }, { "a/b": 2, "m~n": 2 }), [
    { op: "replace", path: "/a~1b", value: 2 },
    { op: "replace", path: "/m~0n", value: 2 },
  ]);
});

test("the diff changes neither argument", () => {
  const before = smallMixed();
  const after = smallMixed();
  after.tracks.pop();
  after.set.tempo = 90;
  const keptBefore = copy(before);
  const keptAfter = copy(after);
  diff(before, after);
  assert.deepEqual(before, keptBefore);
  assert.deepEqual(after, keptAfter);
});

test("the values in a patch are copies, not shared with after", () => {
  const after = { list: [{ x: 1 }] };
  const operations = diff({ list: [] }, after);
  at(after.list, 0).x = 2;
  assert.deepEqual(operations, [{ op: "add", path: "/list/0", value: { x: 1 } }]);
});

test("a parameter change touches only that parameter's value and display", () => {
  const before = smallMixed();
  const after = smallMixed();
  const volume = at(after.tracks, 1).mixer.volume;
  volume.value = 0.5;
  volume.display = "-12.0 dB";
  assert.deepEqual(roundTrip(before, after), [
    { op: "replace", path: "/tracks/1/mixer/volume/value", value: 0.5 },
    { op: "replace", path: "/tracks/1/mixer/volume/display", value: "-12.0 dB" },
  ]);
});

test("snapshot edits round-trip and the result validates", () => {
  const edits: ((s: Snapshot) => void)[] = [
    (s) => {
      s.tracks.splice(2, 1);
    },
    (s) => {
      s.tracks.push(copy(at(s.tracks, 3)));
    },
    (s) => {
      at(s.tracks, 1).devices = [];
    },
    (s) => {
      at(s.tracks, 3).devices.unshift(copy(at(at(s.tracks, 1).devices, 0)));
    },
    (s) => {
      delete at(s.tracks, 1).group_parent;
    },
    (s) => {
      const parent = at(s.tracks, 1).group_parent;
      assert.ok(parent);
      at(s.tracks, 4).group_parent = copy(parent);
    },
    (s) => {
      s.set = { tempo: 98.5, time_signature: { numerator: 7, denominator: 8 }, loop: { enabled: true, start_beats: 8, length_beats: 2 } };
    },
    (s) => {
      s.tracks.reverse();
    },
  ];
  for (const edit of edits) {
    const before = smallMixed();
    const after = smallMixed();
    edit(after);
    roundTrip(before, after);
    assert.deepEqual(schemaErrors(SNAPSHOT_SCHEMA, applyPatch(before, diff(before, after))), []);
  }
});
