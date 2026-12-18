// The probe map (F7 goals.md Decisions 2, 3 and 5, plan Phase 5).
import assert from "node:assert/strict";
import { test } from "node:test";

import type { DiagnosticMessage, Snapshot } from "../../src/contracts";
import { Diagnostics } from "../../src/lom/diagnostics";
import { MAX_TAG, PROBE_PARAMETER, decodeTag, probeMap, probeMapMessage } from "../../src/lom/probes";
import { readOnly } from "../../src/lom/readonly";
import { readSnapshot } from "../../src/lom/snapshot";
import { FakeLive, loadExpected } from "../fakes/fake-live";
import { DEVICE_MESSAGE_SCHEMA, schemaErrors } from "../helpers/schemas";

type Track = Snapshot["tracks"][number];
type Device = Track["devices"][number];
type Parameter = Track["mixer"]["volume"];

function collecting(): { diagnostics: Diagnostics; sent: DiagnosticMessage[] } {
  const sent: DiagnosticMessage[] = [];
  return { diagnostics: new Diagnostics(() => 0, (m) => sent.push(m)), sent };
}

function probes(): Snapshot {
  return loadExpected("probes") as Snapshot;
}

function at<T>(list: T[], index: number): T {
  const item = list[index];
  assert.ok(item !== undefined, `no item ${String(index)}`);
  return item;
}

function track(snapshot: Snapshot, name: string): Track {
  const found = snapshot.tracks.find((t) => t.track_ref.name === name);
  assert.ok(found, `no track ${name}`);
  return found;
}

function probeId(device: Device): Parameter {
  const found = device.parameters.find((p) => p.name === PROBE_PARAMETER);
  assert.ok(found, `no Probe ID on ${device.name}`);
  return found;
}

function parameter(fields: Partial<Parameter>): Parameter {
  return { name: PROBE_PARAMETER, value: 0, display: "", min: 0, max: 1, is_quantized: false, ...fields };
}

test("the probes set maps each top-level probe to its track, tag and offset", () => {
  const { diagnostics, sent } = collecting();
  const snapshot = probes();
  const ref = (name: string): Track["track_ref"] => track(snapshot, name).track_ref;
  assert.deepEqual(probeMap(snapshot, diagnostics), [
    { probe_tag: 564371, track_ref: ref("Plain"), chain_index: 0, latency_offset_samples: 0 },
    { probe_tag: 234343, track_ref: ref("After Comp"), chain_index: 1, latency_offset_samples: 480 },
    { probe_tag: 1032128, track_ref: ref("After Rack"), chain_index: 1, latency_offset_samples: 480 },
    { probe_tag: 131072, track_ref: ref("Dup A"), chain_index: 0, latency_offset_samples: 0 },
    { probe_tag: 131072, track_ref: ref("Dup B"), chain_index: 0, latency_offset_samples: 0 },
  ]);
  assert.deepEqual(sent, [], "display strings parse, so no fallback");
});

test("the probe_map message validates", () => {
  const message = probeMapMessage(probeMap(probes(), collecting().diagnostics));
  assert.equal(message.schema_version, "0.2.0");
  assert.equal(message.type, "probe_map");
  assert.equal(message.entries.length, 5);
  assert.deepEqual(schemaErrors(DEVICE_MESSAGE_SCHEMA, message), []);
  assert.deepEqual(schemaErrors(DEVICE_MESSAGE_SCHEMA, probeMapMessage([])), []);
});

test("a set with no probes gives no entries", () => {
  assert.deepEqual(probeMap(loadExpected("small-mixed") as Snapshot, collecting().diagnostics), []);
  assert.deepEqual(probeMap(loadExpected("empty") as Snapshot, collecting().diagnostics), []);
});

test("the offset sums the effective latency of every device before the probe", () => {
  const snapshot = probes();
  const afterComp = track(snapshot, "After Comp");
  const extra = JSON.parse(JSON.stringify(at(afterComp.devices, 0))) as Device;
  extra.latency_samples = 100;
  afterComp.devices.unshift(extra);
  afterComp.devices.forEach((d, i) => {
    d.chain_index = i;
  });
  const entry = probeMap(snapshot, collecting().diagnostics).find((e) => e.track_ref.name === "After Comp");
  assert.ok(entry);
  assert.equal(entry.latency_offset_samples, 580);
  assert.equal(entry.chain_index, 2);
});

test("devices after the probe don't count toward its offset", () => {
  const snapshot = probes();
  const plain = track(snapshot, "Plain");
  const comp = JSON.parse(JSON.stringify(at(track(snapshot, "After Comp").devices, 0))) as Device;
  comp.chain_index = 1;
  plain.devices.push(comp);
  const entry = probeMap(snapshot, collecting().diagnostics).find((e) => e.track_ref.name === "Plain");
  assert.equal(entry?.latency_offset_samples, 0);
});

test("only plug-ins with a parameter named exactly Probe ID are probes", () => {
  const snapshot = probes();
  // A built-in with a "Probe ID" parameter, an AU probe, and plug-ins with near-miss names.
  const plain = at(track(snapshot, "Plain").devices, 0);
  const builtin = { ...JSON.parse(JSON.stringify(plain)), device_type: "builtin", class_name: "Utility" } as Device;
  const au = { ...JSON.parse(JSON.stringify(plain)), device_type: "au", class_name: "AuPluginDevice" } as Device;
  const lower = JSON.parse(JSON.stringify(plain)) as Device;
  probeId(lower).name = "probe id";
  const spaced = JSON.parse(JSON.stringify(plain)) as Device;
  probeId(spaced).name = "Probe ID ";
  const devices = [builtin, au, lower, spaced];
  devices.forEach((d, i) => {
    d.chain_index = i;
  });
  track(snapshot, "Plain").devices = devices;
  const entries = probeMap(snapshot, collecting().diagnostics).filter((e) => e.track_ref.name === "Plain");
  assert.deepEqual(
    entries.map((e) => e.chain_index),
    [1],
  );
});

test("a probe inside a rack isn't mapped, and the read logs it", () => {
  const lines: string[] = [];
  const snapshot = readSnapshot(readOnly(FakeLive.load("probes")), collecting().diagnostics, (line) => {
    lines.push(line);
  });
  assert.equal(lines.length, 1, lines.join("\n"));
  assert.match(at(lines, 0), /live_set tracks 2 devices 0 chains 0 devices 1/);
  const entries = probeMap(snapshot, collecting().diagnostics);
  assert.equal(
    entries.filter((e) => e.track_ref.name === "In Rack").length,
    0,
  );
});

test("the tag comes from the display string when it parses", () => {
  const { diagnostics, sent } = collecting();
  assert.equal(decodeTag(parameter({ value: 0.25, display: "564371" }), diagnostics, "t"), 564371);
  assert.equal(decodeTag(parameter({ value: 0, display: "0" }), diagnostics, "t"), 0);
  assert.equal(decodeTag(parameter({ value: 1, display: String(MAX_TAG) }), diagnostics, "t"), MAX_TAG);
  assert.deepEqual(sent, []);
});

test("a display string that doesn't parse falls back to the 0-1 value, and D2.tag_fallback fires", () => {
  const { diagnostics, sent } = collecting();
  const tag = decodeTag(parameter({ value: 0.5382266640663147, display: "Probe 7" }), diagnostics, "Plain, chain 0");
  assert.equal(tag, 564371);
  assert.equal(sent.length, 1);
  const message = at(sent, 0);
  assert.equal(message.code, "D2.tag_fallback");
  assert.equal(message.decision, 2);
  assert.equal(message.severity, "warn");
  assert.equal(message.observed, "Probe 7");
  assert.equal(message.detail, "Plain, chain 0");
  assert.deepEqual(schemaErrors(DEVICE_MESSAGE_SCHEMA, message), []);
});

test("with a real range, the fallback uses the value as it is", () => {
  const { diagnostics, sent } = collecting();
  assert.equal(decodeTag(parameter({ value: 564371, max: MAX_TAG, display: "" }), diagnostics, "t"), 564371);
  assert.equal(decodeTag(parameter({ value: 131071.6, max: MAX_TAG, display: "x" }), diagnostics, "t"), 131072);
  assert.equal(at(sent, 0).code, "D2.tag_fallback");
});

test("display strings that aren't a 20-bit integer fall back", () => {
  for (const display of ["", " 12", "12 ", "1.5", "-3", "1e3", "0x10", String(MAX_TAG + 1)]) {
    const { diagnostics, sent } = collecting();
    assert.equal(decodeTag(parameter({ value: 0.125, display }), diagnostics, "t"), 131072, display);
    assert.equal(sent.length, 1, display);
  }
});

test("a probe whose tag can't be decoded is left out", () => {
  const { diagnostics, sent } = collecting();
  assert.equal(decodeTag(parameter({ value: -0.5, display: "?" }), diagnostics, "t"), undefined);
  assert.equal(decodeTag(parameter({ value: MAX_TAG + 1, max: 2 * MAX_TAG, display: "?" }), diagnostics, "t"), undefined);
  assert.equal(at(sent, 0).code, "D2.tag_fallback");
  const snapshot = probes();
  const id = probeId(at(track(snapshot, "Plain").devices, 0));
  id.display = "?";
  id.value = -0.5;
  const names = probeMap(snapshot, collecting().diagnostics).map((e) => e.track_ref.name);
  assert.deepEqual(names, ["After Comp", "After Rack", "Dup A", "Dup B"]);
});
