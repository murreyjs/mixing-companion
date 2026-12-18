// The fake Live API's observers and the fake scheduler's delays, which the Phase 5 tests rely on.
import assert from "node:assert/strict";
import { test } from "node:test";

import type { LiveValue } from "../../src/lom/live";
import { FakeClock, FakeLive, FakeScheduler } from "../fakes/fake-live";

const VOLUME = "live_set tracks 0 mixer_device volume";

test("an observer fires once while registering, then on each change", () => {
  const fake = FakeLive.load("small-mixed");
  const calls: [LiveValue[], boolean][] = [];
  fake.observe(VOLUME, "value", (values, registering) => calls.push([values, registering]));
  fake.change(VOLUME, "value", 0.5, "-6.0 dB");
  assert.deepEqual(calls, [
    [[0.85], true],
    [[0.5], false],
  ]);
});

test("an observer follows its object, not its path, and calls str_for_value on it", () => {
  const fake = FakeLive.load("small-mixed");
  const seen: LiveValue[] = [];
  const observer = fake.observe("live_set tracks 1 devices 0 parameters 0", "value", (values) => seen.push(values[0] ?? ""));
  // Move Kick's device to Keys' chain: the observer's path no longer leads to it.
  const kick = fake.node("live_set tracks 1");
  const keys = fake.node("live_set tracks 3");
  const device = (kick.devices as unknown[]).pop();
  (keys.devices as unknown[]).unshift(device);
  fake.change("live_set tracks 3 devices 0 parameters 0", "value", 0, "Off");
  assert.deepEqual(seen.slice(1), [0]);
  assert.deepEqual(observer.call("str_for_value", 0), ["Off"]);
});

test("a released observer stops firing", () => {
  const fake = FakeLive.load("small-mixed");
  let count = 0;
  const observer = fake.observe(VOLUME, "value", () => (count += 1));
  observer.release();
  fake.change(VOLUME, "value", 0.5, "-6.0 dB");
  assert.equal(count, 1);
  assert.equal(fake.active().length, 0);
});

test("a list property's callback carries its children's ids", () => {
  const fake = FakeLive.load("small-mixed");
  const seen: LiveValue[][] = [];
  fake.observe("live_set", "return_tracks", (values) => seen.push(values));
  const ids = (fake.node("live_set").return_tracks as { id: number }[]).map((t) => t.id);
  assert.deepEqual(seen, [["id", ids[0] ?? -1, "id", ids[1] ?? -1]]);
});

test("the fake scheduler runs callbacks by due time and moves the clock", () => {
  const clock = new FakeClock();
  const scheduler = new FakeScheduler(clock);
  const order: string[] = [];
  scheduler.later(() => order.push(`b@${String(clock.time)}`), 100);
  scheduler.later(() => order.push(`a@${String(clock.time)}`));
  scheduler.later(() => {
    order.push(`c@${String(clock.time)}`);
    scheduler.later(() => order.push(`d@${String(clock.time)}`), 10);
  }, 100);
  scheduler.runUntil(50);
  assert.deepEqual(order, ["a@0"]);
  assert.equal(clock.time, 50);
  scheduler.drain();
  assert.deepEqual(order, ["a@0", "b@100", "c@100", "d@110"]);
  assert.equal(scheduler.pending, 0);
});
