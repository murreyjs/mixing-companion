// The generated contract types exist and match the schema shape. This is a compile-time check:
// if codegen drops or renames a field, `npm test` fails at the tsc step.

import assert from "node:assert/strict";
import { test } from "node:test";

import type { ServiceMessage, Snapshot, TrackRef } from "../../src/contracts";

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
