// The generated contract types exist and match the schema shape. This is a compile-time check:
// if codegen drops or renames a field, `npm test` fails at the tsc step.

import assert from "node:assert/strict";
import { test } from "node:test";

import type {
  DeviceMessage,
  DiagnosticMessage,
  ProbeMapMessage,
  ServiceMessage,
  Snapshot,
  TrackRef,
} from "../../src/contracts";

test("generated snapshot types describe a minimal snapshot", () => {
  const master: TrackRef = { lom_id: 3, index: 0, name: "Master" };
  const volume = { name: "Master Volume", value: 0.85, display: "0.0 dB", min: 0, max: 1, is_quantized: false };
  const snapshot: Snapshot = {
    schema_version: "0.1.0",
    set: {
      tempo: 120,
      time_signature: { numerator: 4, denominator: 4 },
      loop: { enabled: false, start_beats: 0, length_beats: 16 },
    },
    tracks: [
      {
        track_ref: master,
        kind: "master",
        output_routing: { type: "Ext. Out", channel: "1/2" },
        mixer: { volume, pan: { ...volume, name: "Master Pan", value: 0 }, mute: false, solo: false },
        sends: [],
        devices: [],
      },
    ],
  };
  assert.equal(snapshot.tracks[0]?.track_ref.name, "Master");
});

// The device accepts only these service -> device commands (CLAUDE.md, IMPLEMENTATION.md §4.3).
// If the ServiceMessage union gains a member, the `never` assignment stops compiling.
function commandName(message: ServiceMessage): string {
  switch (message.type) {
    case "request_snapshot":
    case "play":
    case "stop":
      return message.type;
    case "set_loop":
      return `set_loop ${String(message.start_beats)}+${String(message.length_beats)}`;
    case "status":
      return `status ${message.text}`;
    default: {
      const unexpected: never = message;
      return unexpected;
    }
  }
}

test("service -> device messages are exactly the five allowed commands", () => {
  const correlation_id = "0b6f4f3e-8c1a-4c55-9d38-2f1e6f0a9b11";
  const message: ServiceMessage = {
    schema_version: "0.1.0",
    type: "set_loop",
    correlation_id,
    start_beats: 32,
    length_beats: 16,
  };
  assert.equal(commandName(message), "set_loop 32+16");
});

// Snapshot 0.2.0: a device carries the Live API's latency_in_samples (F7 goals.md Decision 4).
test("generated snapshot types carry a device's latency", () => {
  type Device = Snapshot["tracks"][number]["devices"][number];
  const device: Device = {
    class_name: "PluginDevice",
    name: "MC Probe",
    device_type: "vst3",
    chain_index: 1,
    latency_samples: 0,
    parameters: [],
  };
  assert.equal(device.latency_samples, 0);
});

// Device protocol 0.2.0: the device knows only the probe's tag, so the UUID is optional
// (F7 goals.md Decision 4).
test("generated probe_map entries accept a tag without a probe instance id", () => {
  type Entry = ProbeMapMessage["entries"][number];
  const entry: Entry = {
    probe_tag: 7,
    track_ref: { lom_id: 22, index: 1, name: "Kick" },
    chain_index: 1,
    latency_offset_samples: 480,
  };
  assert.equal(entry.latency_offset_samples, 480);
});

// Device protocol 0.2.0: the device reports a broken assumption as a diagnostic
// (F7 goals.md Decision 15).
test("generated diagnostic messages carry a code, its limit and its counts", () => {
  const message: DiagnosticMessage = {
    schema_version: "0.2.0",
    type: "diagnostic",
    code: "D6.unknown_class",
    decision: 6,
    severity: "warn",
    observed: "HybridReverb",
    limit: "known built-in, plug-in and Max for Live classes",
    count: 1,
    first_seen: "2026-12-16T14:03:11.250Z",
    last_seen: "2026-12-16T14:03:11.250Z",
  };
  const any: DeviceMessage = message;
  assert.equal(any.type, "diagnostic");
});
