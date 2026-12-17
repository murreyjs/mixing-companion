// Phase 4's assumption checks fire on a tree built to break their limit (F7 Decision 15).
// The standard trees stay quiet: see snapshot.test.ts.
import assert from "node:assert/strict";
import { test } from "node:test";

import type { DiagnosticMessage } from "../../src/contracts";
import { Diagnostics } from "../../src/lom/diagnostics";
import { readOnly } from "../../src/lom/readonly";
import { FULL_READ_SLOW_MS, SLICE_BUDGET_MS, readSliced, readSnapshot } from "../../src/lom/snapshot";
import { checkVersions } from "../../src/lom/versions";
import { FakeClock, FakeLive, FakeScheduler } from "../fakes/fake-live";
import { DIAGNOSTIC_SCHEMA, schemaErrors } from "../helpers/schemas";

function collecting(now: () => number = () => 0): { diagnostics: Diagnostics; sent: DiagnosticMessage[] } {
  const sent: DiagnosticMessage[] = [];
  return { diagnostics: new Diagnostics(now, (m) => sent.push(m)), sent };
}

function only(sent: DiagnosticMessage[], code: string): DiagnosticMessage {
  assert.deepEqual(
    sent.map((m) => m.code),
    [code],
  );
  const message = sent[0];
  assert.ok(message);
  assert.deepEqual(schemaErrors(DIAGNOSTIC_SCHEMA, message), []);
  return message;
}

test("D5.rack_reports_latency fires when a rack reports its own latency", () => {
  const fake = FakeLive.load("probes");
  fake.node("live_set tracks 2 devices 0").latency_in_samples = 100;
  const { diagnostics, sent } = collecting();
  const snapshot = readSnapshot(readOnly(fake), diagnostics);
  const message = only(sent, "D5.rack_reports_latency");
  assert.equal(message.decision, 5);
  assert.equal(message.severity, "warn");
  assert.equal(message.observed, 100);
  assert.equal(message.limit, 0);
  // The chains still decide the rack's latency.
  assert.equal(snapshot.tracks[2]?.devices[0]?.latency_samples, 480);
});

test("D6.unknown_class fires on a class outside the known lists, reported as builtin", () => {
  const fake = FakeLive.load("small-mixed");
  fake.node("live_set tracks 1 devices 0").class_name = "FutureEq";
  const { diagnostics, sent } = collecting();
  const snapshot = readSnapshot(readOnly(fake), diagnostics);
  const message = only(sent, "D6.unknown_class");
  assert.equal(message.decision, 6);
  assert.equal(message.observed, "FutureEq");
  assert.equal(snapshot.tracks[1]?.devices[0]?.device_type, "builtin");
});

test("D6.routing_shape fires on unwrapped routing JSON, and the reader still finds the name", () => {
  const fake = FakeLive.load("small-mixed");
  fake.node("live_set tracks 1").output_routing_type = '{"display_name": "Drums", "identifier": 0}';
  const { diagnostics, sent } = collecting();
  const snapshot = readSnapshot(readOnly(fake), diagnostics);
  const message = only(sent, "D6.routing_shape");
  assert.equal(message.decision, 6);
  assert.equal(snapshot.tracks[1]?.output_routing.type, "Drums");
});

test("D6.routing_shape fires on routing that isn't JSON, and the routing is left empty", () => {
  const fake = FakeLive.load("small-mixed");
  fake.node("live_set tracks 1").output_routing_channel = "Track In";
  const { diagnostics, sent } = collecting();
  const snapshot = readSnapshot(readOnly(fake), diagnostics);
  only(sent, "D6.routing_shape");
  assert.equal(snapshot.tracks[1]?.output_routing.channel, "");
});

test("D6.untested_version is info, and fires when Live or Max differs from Phase 3's", () => {
  const fake = FakeLive.load("empty");
  fake.node("live_app").$versions = [12, 1, 5];
  const { diagnostics, sent } = collecting();
  const versions = checkVersions(readOnly(fake), "8.5.8", diagnostics);
  assert.deepEqual(versions, { live_version: "12.1.5", max_version: "8.5.8" });
  const message = only(sent, "D6.untested_version");
  assert.equal(message.severity, "info");
  assert.equal(message.observed, "Live 12.1.5, Max 8.5.8");
  assert.equal(message.limit, "Live 11.3.43, Max 8.5.8");

  const maxOnly = collecting();
  checkVersions(readOnly(FakeLive.load("empty")), "8.6.5", maxOnly.diagnostics);
  only(maxOnly.sent, "D6.untested_version");
});

test("D6.untested_version stays quiet on Live 11.3.43 and Max 8.5.8", () => {
  const { diagnostics, sent } = collecting();
  const versions = checkVersions(readOnly(FakeLive.load("empty")), "8.5.8", diagnostics);
  assert.deepEqual(versions, { live_version: "11.3.43", max_version: "8.5.8" });
  assert.deepEqual(sent, []);
});

function slicedRead(opMs: number): DiagnosticMessage[] {
  const clock = new FakeClock();
  const fake = FakeLive.load("small-mixed", clock);
  fake.costMs = opMs;
  const scheduler = new FakeScheduler(clock);
  const { diagnostics, sent } = collecting(() => clock.time);
  readSliced(readOnly(fake), scheduler, diagnostics, SLICE_BUDGET_MS, () => undefined);
  scheduler.drain();
  return sent;
}

test("D7.full_read_slow fires when a full read takes over 20 s", () => {
  const message = only(slicedRead(1000), "D7.full_read_slow");
  assert.equal(message.decision, 7);
  assert.equal(message.limit, FULL_READ_SLOW_MS);
  assert.ok(typeof message.observed === "number" && message.observed > FULL_READ_SLOW_MS);
});

test("D7.full_read_slow stays quiet on a quick read", () => {
  assert.deepEqual(slicedRead(0.1), []);
});
