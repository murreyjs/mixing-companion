// Full snapshot from each fake tree (F7 plan Phase 4, goals.md Decisions 5 and 6).
import assert from "node:assert/strict";
import { test } from "node:test";

import type { DiagnosticMessage } from "../../src/contracts";
import { Diagnostics } from "../../src/lom/diagnostics";
import { readOnly } from "../../src/lom/readonly";
import { readSnapshot, startFullRead } from "../../src/lom/snapshot";
import { FakeLive, loadExpected } from "../fakes/fake-live";
import { SNAPSHOT_SCHEMA, schemaErrors } from "../helpers/schemas";

const TREES = ["empty", "small-mixed", "plugins", "probes"];

function collecting(): { diagnostics: Diagnostics; sent: DiagnosticMessage[] } {
  const sent: DiagnosticMessage[] = [];
  return { diagnostics: new Diagnostics(() => 0, (m) => sent.push(m)), sent };
}

for (const name of TREES) {
  test(`${name}: the snapshot validates and equals its expected file`, () => {
    const { diagnostics, sent } = collecting();
    const fake = FakeLive.load(name);
    const snapshot = readSnapshot(readOnly(fake), diagnostics);
    assert.deepEqual(schemaErrors(SNAPSHOT_SCHEMA, snapshot), []);
    assert.deepEqual(snapshot, loadExpected(name));
    assert.deepEqual(sent, [], "standard trees fire no diagnostics");
  });

  test(`${name}: the read never asks for a property the object lacks`, () => {
    // The master has no routing, mute or solo (phase-3-results.md, check 4).
    const fake = FakeLive.load(name);
    readSnapshot(readOnly(fake), collecting().diagnostics);
    assert.deepEqual(fake.misses, []);
  });
}

test("a rack's latency is its longest chain's total, not its own value", () => {
  const snapshot = readSnapshot(readOnly(FakeLive.load("probes")), collecting().diagnostics);
  const inRack = snapshot.tracks[2];
  assert.equal(inRack?.track_ref.name, "In Rack");
  assert.equal(inRack.devices[0]?.latency_samples, 480);
});

test("nested racks add up through every level", () => {
  const fake = FakeLive.load("probes");
  // Put a copy of the In Rack rack into its own empty second chain, with a 100-sample device
  // added to the copy's first chain.
  const rack = fake.node("live_set tracks 2 devices 0");
  const chains = rack.chains as { devices: unknown[] }[];
  const outer = JSON.parse(JSON.stringify(rack)) as typeof rack;
  const extra = JSON.parse(JSON.stringify(chains[0]?.devices[0])) as Record<string, unknown>;
  extra.latency_in_samples = 100;
  (outer.chains as { devices: unknown[] }[])[0]?.devices.push(extra);
  chains[1]?.devices.push(outer);
  const snapshot = readSnapshot(readOnly(fake), collecting().diagnostics);
  // Chain 2 now holds a rack whose first chain is 480 + 0 + 100 samples, longer than chain 1's 480.
  assert.equal(snapshot.tracks[2]?.devices[0]?.latency_samples, 580);
});

test("a full read isn't complete until its last step", () => {
  const read = startFullRead(readOnly(FakeLive.load("small-mixed")), collecting().diagnostics);
  assert.throws(() => read.snapshot());
  let steps = 1;
  while (!read.step()) steps += 1;
  assert.ok(steps > 1, "the read is split into steps");
  assert.deepEqual(read.snapshot(), loadExpected("small-mixed"));
});
