// The device on load: a sliced full read, then one snapshot message at revision 0 (plan Phase 4)
// and the probe map (Phase 5).
import assert from "node:assert/strict";
import { test } from "node:test";

import { Companion } from "../../src/lom/device";
import { FakeClock, FakeLive, FakeScheduler, loadExpected } from "../fakes/fake-live";
import { DEVICE_MESSAGE_SCHEMA, schemaErrors } from "../helpers/schemas";

function setup(name: string, maxVersion = "8.5.8"): {
  fake: FakeLive;
  scheduler: FakeScheduler;
  sent: string[];
  companion: Companion;
} {
  const clock = new FakeClock();
  const fake = FakeLive.load(name, clock);
  fake.costMs = 0.1;
  const scheduler = new FakeScheduler(clock);
  const sent: string[] = [];
  const companion = new Companion(fake, scheduler, (json) => sent.push(json), maxVersion);
  return { fake, scheduler, sent, companion };
}

test("on load the device sends one snapshot message at revision 0, then the probe map", () => {
  const { scheduler, sent, companion } = setup("small-mixed");
  companion.load();
  scheduler.drain();
  assert.equal(sent.length, 2);
  assert.deepEqual(JSON.parse(sent[1] ?? ""), { schema_version: "0.2.0", type: "probe_map", entries: [] });
  const message: unknown = JSON.parse(sent[0] ?? "");
  assert.deepEqual(schemaErrors(DEVICE_MESSAGE_SCHEMA, message), []);
  assert.deepEqual(message, {
    schema_version: "0.2.0",
    type: "snapshot",
    revision: 0,
    snapshot: loadExpected("small-mixed"),
  });
});

test("load reads in slices: nothing is read or sent before the first slice", () => {
  const { fake, sent, companion } = setup("small-mixed");
  companion.load();
  assert.deepEqual(sent, []);
  assert.equal(fake.recorded.filter((r) => r.path.startsWith("live_set")).length, 0);
});

test("the device reaches Live only through the read-only wrapper", () => {
  const { fake, scheduler, companion } = setup("probes");
  companion.load();
  scheduler.drain();
  assert.deepEqual(
    fake.recorded.filter((r) => r.op === "set"),
    [],
  );
});

test("an untested version is reported alongside the snapshot", () => {
  const { scheduler, sent, companion } = setup("empty", "8.6.5");
  companion.load();
  scheduler.drain();
  const messages = sent.map((s) => JSON.parse(s) as { type: string; code?: string });
  for (const m of messages) assert.deepEqual(schemaErrors(DEVICE_MESSAGE_SCHEMA, m), []);
  assert.deepEqual(
    messages.map((m) => m.code ?? m.type),
    ["D6.untested_version", "snapshot", "probe_map"],
  );
});
