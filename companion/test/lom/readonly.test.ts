// The read-only wrapper (REQ-4, F7 goals.md Decision 7): set and call outside the allowlist
// throw before they reach Live, and a full read stays inside it.
import assert from "node:assert/strict";
import { test } from "node:test";

import { Diagnostics } from "../../src/lom/diagnostics";
import { isAllowedCall, isAllowedSet, readOnly } from "../../src/lom/readonly";
import { readSnapshot } from "../../src/lom/snapshot";
import { FakeLive } from "../fakes/fake-live";

const TREES = ["empty", "small-mixed", "plugins", "probes"];
const PARAM = "live_set tracks 0 mixer_device volume";

test("only the arrangement loop may be set", () => {
  for (const property of ["loop_start", "loop_length", "loop"]) {
    assert.equal(isAllowedSet("live_set", property), true, property);
  }
  for (const [path, property] of [
    ["live_set", "tempo"],
    ["live_set", "current_song_time"],
    ["live_set tracks 0", "name"],
    ["live_set tracks 0", "mute"],
    ["live_set tracks 0", "loop"],
    [PARAM, "value"],
  ] as const) {
    assert.equal(isAllowedSet(path, property), false, `${path} ${property}`);
  }
});

test("only transport, display and version calls are allowed", () => {
  assert.equal(isAllowedCall("live_set", "start_playing"), true);
  assert.equal(isAllowedCall("live_set", "stop_playing"), true);
  assert.equal(isAllowedCall(PARAM, "str_for_value"), true);
  assert.equal(isAllowedCall("live_set tracks 2 devices 0 parameters 1", "str_for_value"), true);
  for (const fn of ["get_major_version", "get_minor_version", "get_bugfix_version"]) {
    assert.equal(isAllowedCall("live_app", fn), true, fn);
  }
  for (const [path, fn] of [
    ["live_set", "create_audio_track"],
    ["live_set", "delete_track"],
    ["live_set", "undo"],
    ["live_set", "continue_playing"],
    ["live_set tracks 0", "start_playing"],
    ["live_set tracks 0", "stop_all_clips"],
    ["live_set tracks 0 devices 0", "store_chosen_bank"],
    ["live_set tracks 0", "delete_device"],
    ["live_app", "start_playing"],
  ] as const) {
    assert.equal(isAllowedCall(path, fn), false, `${path} ${fn}`);
  }
});

test("a disallowed set or call throws and never reaches Live", () => {
  const fake = FakeLive.load("small-mixed");
  const live = readOnly(fake);
  assert.throws(() => {
    live.set("live_set", "tempo", 140);
  }, /read-only/);
  assert.throws(() => {
    live.set(PARAM, "value", 1);
  }, /read-only/);
  assert.throws(() => live.call("live_set", "delete_track", 0), /read-only/);
  assert.deepEqual(fake.recorded, []);
  assert.equal(fake.node("live_set").tempo, 85);
});

test("allowed sets, calls and reads pass through", () => {
  const fake = FakeLive.load("small-mixed");
  const live = readOnly(fake);
  live.set("live_set", "loop_start", 4);
  assert.equal(fake.node("live_set").loop_start, 4);
  assert.deepEqual(live.call(PARAM, "str_for_value", 0.85), ["0.0 dB"]);
  assert.deepEqual(live.call("live_app", "get_major_version"), [11]);
  assert.deepEqual(live.get("live_set", "tempo"), [85]);
  assert.equal(live.id("live_set"), 1);
  assert.equal(live.getChildren("live_set", "return_tracks").length, 2);
});

for (const name of TREES) {
  test(`a full read of ${name} sets nothing and calls only str_for_value`, () => {
    const fake = FakeLive.load(name);
    readSnapshot(readOnly(fake), new Diagnostics(() => 0, () => undefined));
    assert.deepEqual(
      fake.recorded.filter((r) => r.op === "set"),
      [],
    );
    for (const r of fake.recorded.filter((c) => c.op === "call")) {
      assert.equal(r.name, "str_for_value", `${r.path} ${r.name}`);
    }
  });
}

test("an observer's calls go through the allowlist too", () => {
  const fake = FakeLive.load("small-mixed");
  const live = readOnly(fake);
  const seen: number[] = [];
  const observer = live.observe(PARAM, "value", (values) => seen.push(Number(values[0])));
  assert.deepEqual(seen, [0.85]);
  assert.deepEqual(observer.call("str_for_value", 0.85), ["0.0 dB"]);
  assert.throws(() => observer.call("store_chosen_bank", 0), /read-only/);
  assert.deepEqual(
    fake.recorded.filter((r) => r.op === "observerCall").map((r) => r.name),
    ["str_for_value"],
  );
  observer.release();
  assert.equal(fake.active().length, 0);
});
