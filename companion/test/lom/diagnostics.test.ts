// Diagnostics: deduplicated by code, counted, and sent at most once a minute (F7 Decision 15).
import assert from "node:assert/strict";
import { test } from "node:test";

import type { DiagnosticMessage } from "../../src/contracts";
import { DIAGNOSTIC_INTERVAL_MS, Diagnostics } from "../../src/lom/diagnostics";
import type { DiagnosticEvent } from "../../src/lom/diagnostics";
import { DIAGNOSTIC_SCHEMA, schemaErrors } from "../helpers/schemas";

const T0 = Date.UTC(2026, 11, 16, 14, 3, 11, 250);

const LARGE: DiagnosticEvent = {
  code: "D8.snapshot_large",
  decision: 8,
  severity: "warn",
  observed: 1310720,
  limit: 1048576,
};

function harness(): { diagnostics: Diagnostics; sent: DiagnosticMessage[]; at: (ms: number) => void } {
  let now = T0;
  const sent: DiagnosticMessage[] = [];
  const diagnostics = new Diagnostics(
    () => now,
    (m) => sent.push(m),
  );
  return {
    diagnostics,
    sent,
    at: (ms) => {
      now = T0 + ms;
    },
  };
}

test("the first event for a code is sent at once, to the second", () => {
  const { diagnostics, sent } = harness();
  diagnostics.report(LARGE);
  assert.deepEqual(sent, [
    {
      schema_version: "0.2.0",
      type: "diagnostic",
      code: "D8.snapshot_large",
      decision: 8,
      severity: "warn",
      observed: 1310720,
      limit: 1048576,
      count: 1,
      first_seen: "2026-12-16T14:03:11Z",
      last_seen: "2026-12-16T14:03:11Z",
    },
  ]);
  assert.deepEqual(schemaErrors(DIAGNOSTIC_SCHEMA, sent[0]), []);
});

test("repeats within a minute are counted, and flushed once the minute has passed", () => {
  const { diagnostics, sent, at } = harness();
  diagnostics.report(LARGE);
  at(10_000);
  diagnostics.report({ ...LARGE, observed: 2000000, detail: "second" });
  assert.equal(sent.length, 1);
  at(DIAGNOSTIC_INTERVAL_MS - 1);
  diagnostics.flush();
  assert.equal(sent.length, 1);
  at(DIAGNOSTIC_INTERVAL_MS);
  diagnostics.flush();
  assert.equal(sent.length, 2);
  const update = sent[1];
  assert.equal(update?.count, 2);
  assert.equal(update.observed, 2000000);
  assert.equal(update.detail, "second");
  assert.equal(update.first_seen, "2026-12-16T14:03:11Z");
  assert.equal(update.last_seen, "2026-12-16T14:03:21Z");
  assert.deepEqual(schemaErrors(DIAGNOSTIC_SCHEMA, update), []);
  diagnostics.flush();
  assert.equal(sent.length, 2, "nothing new to send");
});

test("an event a minute after the last message is sent at once", () => {
  const { diagnostics, sent, at } = harness();
  diagnostics.report(LARGE);
  at(DIAGNOSTIC_INTERVAL_MS + 5_000);
  diagnostics.report(LARGE);
  assert.equal(sent.length, 2);
  assert.equal(sent[1]?.count, 2);
});

test("each code has its own count and its own minute", () => {
  const { diagnostics, sent, at } = harness();
  diagnostics.report(LARGE);
  at(1_000);
  diagnostics.report({ code: "D6.unknown_class", decision: 6, severity: "warn", observed: "X", limit: "known" });
  assert.deepEqual(
    sent.map((m) => [m.code, m.count]),
    [
      ["D8.snapshot_large", 1],
      ["D6.unknown_class", 1],
    ],
  );
});

test("flush with nothing reported sends nothing", () => {
  const { diagnostics, sent, at } = harness();
  at(DIAGNOSTIC_INTERVAL_MS * 3);
  diagnostics.flush();
  assert.deepEqual(sent, []);
});

test("with a scheduler, a pending count goes out when its minute ends", () => {
  let now = T0;
  const sent: DiagnosticMessage[] = [];
  const timers: { due: number; fn: () => void }[] = [];
  const diagnostics = new Diagnostics(
    () => now,
    (m) => sent.push(m),
    (fn, delayMs) => timers.push({ due: now + delayMs, fn }),
  );
  diagnostics.report(LARGE);
  assert.equal(timers.length, 0, "nothing pending, so no timer");
  now = T0 + 5000;
  diagnostics.report(LARGE);
  now = T0 + 9000;
  diagnostics.report(LARGE);
  assert.equal(timers.length, 1, "one timer per pending entry");
  assert.equal(timers[0]?.due, T0 + DIAGNOSTIC_INTERVAL_MS);
  now = T0 + DIAGNOSTIC_INTERVAL_MS;
  timers.shift()?.fn();
  assert.equal(sent.length, 2);
  assert.equal(sent[1]?.count, 3);
  assert.equal(timers.length, 0, "nothing pending after the send");
  now = T0 + DIAGNOSTIC_INTERVAL_MS + 1000;
  diagnostics.report(LARGE);
  assert.equal(timers.length, 1);
  assert.equal(timers[0].due, T0 + 2 * DIAGNOSTIC_INTERVAL_MS);
});
