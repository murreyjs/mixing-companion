// Snapshot messages as JSON text, and their size in UTF-8 (F7 Decisions 8 and 15).
import assert from "node:assert/strict";
import { test } from "node:test";

import type { DiagnosticMessage, Snapshot } from "../../src/contracts";
import { Diagnostics } from "../../src/lom/diagnostics";
import { SNAPSHOT_LARGE_BYTES, encodeSnapshot, utf8Length } from "../../src/lom/messages";
import { loadExpected } from "../fakes/fake-live";
import { SNAPSHOT_MESSAGE_SCHEMA, schemaErrors } from "../helpers/schemas";

function collecting(): { diagnostics: Diagnostics; sent: DiagnosticMessage[] } {
  const sent: DiagnosticMessage[] = [];
  return { diagnostics: new Diagnostics(() => 0, (m) => sent.push(m)), sent };
}

test("utf8Length counts bytes as UTF-8 does", () => {
  assert.equal(utf8Length(""), 0);
  assert.equal(utf8Length("abc"), 3);
  assert.equal(utf8Length("é"), 2);
  assert.equal(utf8Length("日本"), 6);
  assert.equal(utf8Length("🎛"), 4);
  const mixed = 'Kick "1"\t\\ é 日本 🎛 $1 #0;';
  assert.equal(utf8Length(mixed), Buffer.byteLength(mixed, "utf8"));
});

test("encodeSnapshot writes a snapshot message that validates", () => {
  const snapshot = loadExpected("small-mixed") as Snapshot;
  const { diagnostics, sent } = collecting();
  const message: unknown = JSON.parse(encodeSnapshot(snapshot, 0, diagnostics));
  assert.deepEqual(schemaErrors(SNAPSHOT_MESSAGE_SCHEMA, message), []);
  assert.deepEqual(message, { schema_version: "0.2.0", type: "snapshot", revision: 0, snapshot });
  assert.deepEqual(sent, []);
});

test("D8.snapshot_large fires above 1 MB of JSON", () => {
  const snapshot = loadExpected("plugins") as Snapshot;
  const device = snapshot.tracks[0]?.devices[0];
  assert.ok(device);
  const name = "x".repeat(200);
  for (let i = 0; i < 6000; i++) {
    device.parameters.push({ name, value: 0, display: "0", min: 0, max: 1, is_quantized: false });
  }
  const { diagnostics, sent } = collecting();
  const json = encodeSnapshot(snapshot, 3, diagnostics);
  assert.equal(sent.length, 1);
  assert.equal(sent[0]?.code, "D8.snapshot_large");
  assert.equal(sent[0].decision, 8);
  assert.equal(sent[0].severity, "warn");
  assert.equal(sent[0].observed, utf8Length(json));
  assert.equal(sent[0].limit, SNAPSHOT_LARGE_BYTES);
});
