// The full read runs in Task slices, never one blocking loop (F7 goals.md Decision 7).
import assert from "node:assert/strict";
import { test } from "node:test";

import type { Snapshot } from "../../src/contracts";
import { Diagnostics } from "../../src/lom/diagnostics";
import { readOnly } from "../../src/lom/readonly";
import { SLICE_BUDGET_MS, readSliced, readSnapshot } from "../../src/lom/snapshot";
import { FakeClock, FakeLive, FakeScheduler } from "../fakes/fake-live";

const TREES = ["empty", "small-mixed", "plugins", "probes"];
/** Phase 3 measured about 0.1 ms per get or call after re-pointing. */
const OP_MS = 0.1;
/** A slice may overrun its budget by at most one unit of work: one parameter's reads. */
const ONE_UNIT_MS = 10 * OP_MS;

function quiet(): Diagnostics {
  return new Diagnostics(() => 0, () => undefined);
}

for (const name of TREES) {
  test(`${name}: the sliced read equals a one-pass read, and no slice overruns`, () => {
    const clock = new FakeClock();
    const fake = FakeLive.load(name, clock);
    fake.costMs = OP_MS;
    const scheduler = new FakeScheduler(clock);
    let result: Snapshot | undefined;
    readSliced(readOnly(fake), scheduler, quiet(), SLICE_BUDGET_MS, (s) => {
      result = s;
    });
    scheduler.drain();
    assert.ok(result, "done was called");
    assert.deepEqual(result, readSnapshot(readOnly(FakeLive.load(name)), quiet()));
    for (const ms of scheduler.sliceMs) {
      assert.ok(ms <= SLICE_BUDGET_MS + ONE_UNIT_MS, `a slice took ${String(ms)} ms`);
    }
  });
}

test("a large read takes many slices", () => {
  const clock = new FakeClock();
  const fake = FakeLive.load("probes", clock);
  fake.costMs = OP_MS;
  const scheduler = new FakeScheduler(clock);
  readSliced(readOnly(fake), scheduler, quiet(), SLICE_BUDGET_MS, () => undefined);
  scheduler.drain();
  // probes reads about 70 parameters at about 0.7 ms each: well over one 5 ms budget.
  assert.ok(scheduler.sliceMs.length > 5, `${String(scheduler.sliceMs.length)} slices`);
});

test("readSliced does no work until its first slice runs", () => {
  const clock = new FakeClock();
  const fake = FakeLive.load("small-mixed", clock);
  const scheduler = new FakeScheduler(clock);
  let done = false;
  readSliced(readOnly(fake), scheduler, quiet(), SLICE_BUDGET_MS, () => {
    done = true;
  });
  assert.deepEqual(fake.recorded, []);
  assert.equal(done, false);
  scheduler.drain();
  assert.equal(done, true);
});
