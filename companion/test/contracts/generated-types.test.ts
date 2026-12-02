// The generated contract types exist and match the schema shape. This is a compile-time check:
// if codegen drops or renames a field, `npm test` fails at the tsc step.

import assert from "node:assert/strict";
import { test } from "node:test";

import type { Snapshot, TrackRef } from "../../src/contracts";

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
