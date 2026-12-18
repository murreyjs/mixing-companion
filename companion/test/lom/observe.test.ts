// Value observers and the flush (F7 goals.md Decision 7, plan Phase 5, phase-5.md 5c): a change
// in Live gives one snapshot_patch per flush, the patched snapshot equals a fresh read, and the
// probe map follows.
import assert from "node:assert/strict";
import { test } from "node:test";

import type { DiagnosticMessage, ProbeMapMessage, Snapshot, SnapshotMessage, SnapshotPatchMessage } from "../../src/contracts";
import { Companion } from "../../src/lom/device";
import { Diagnostics } from "../../src/lom/diagnostics";
import type { PatchOperation } from "../../src/lom/diff";
import { readOnly } from "../../src/lom/readonly";
import { readSnapshot } from "../../src/lom/snapshot";
import { FakeClock, FakeLive, FakeScheduler } from "../fakes/fake-live";
import { applyPatch } from "../helpers/json-patch";
import { checkPatchFixture } from "../helpers/patches";
import { DEVICE_MESSAGE_SCHEMA, schemaErrors } from "../helpers/schemas";

type Message = SnapshotMessage | SnapshotPatchMessage | ProbeMapMessage | DiagnosticMessage;

/** The flush runs this long after the first change (phase-5.md). */
const FLUSH_MS = 100;

interface Rig {
  fake: FakeLive;
  clock: FakeClock;
  scheduler: FakeScheduler;
  companion: Companion;
  logs: string[];
  /** Messages sent since load finished. */
  sent: Message[];
  /** What load sent. */
  loaded: Message[];
  /** The snapshot at revision 0. */
  base: Snapshot;
}

function loaded(name: string): Rig {
  const clock = new FakeClock();
  clock.time = 1_000_000;
  const fake = FakeLive.load(name, clock);
  const scheduler = new FakeScheduler(clock);
  const all: Message[] = [];
  const logs: string[] = [];
  const companion = new Companion(
    fake,
    scheduler,
    (json) => {
      const message = JSON.parse(json) as Message;
      assert.deepEqual(schemaErrors(DEVICE_MESSAGE_SCHEMA, message), [], json);
      all.push(message);
    },
    "8.5.8",
    (line) => logs.push(line),
  );
  companion.load();
  scheduler.drain();
  const loadedMessages = all.splice(0, all.length);
  const first = loadedMessages[0];
  assert.ok(first?.type === "snapshot");
  return { fake, clock, scheduler, companion, logs, sent: all, loaded: loadedMessages, base: first.snapshot };
}

function quiet(): Diagnostics {
  return new Diagnostics(() => 0, () => undefined);
}

function fresh(fake: FakeLive): Snapshot {
  return readSnapshot(readOnly(fake), quiet());
}

function patches(messages: Message[]): SnapshotPatchMessage[] {
  return messages.filter((m): m is SnapshotPatchMessage => m.type === "snapshot_patch");
}

function ops(message: SnapshotPatchMessage): PatchOperation[] {
  return message.operations as unknown as PatchOperation[];
}

/** Applies every patch in order, checking that each one follows the last. */
function replay(base: Snapshot, messages: Message[]): Snapshot {
  let state = base;
  let revision = 0;
  for (const p of patches(messages)) {
    assert.equal(p.base_revision, revision);
    assert.equal(p.revision, revision + 1);
    state = applyPatch(state, ops(p));
    revision = p.revision;
  }
  return state;
}

const KICK_GAIN = "live_set tracks 1 devices 0 parameters 2";

// ---- Load ------------------------------------------------------------------------------------

test("load sends the snapshot, then the probe map, and schedules nothing more", () => {
  const rig = loaded("probes");
  assert.deepEqual(
    rig.loaded.map((m) => m.type),
    ["snapshot", "probe_map"],
  );
  const map = rig.loaded[1] as ProbeMapMessage;
  assert.equal(map.entries.length, 5);
  assert.equal(rig.scheduler.pending, 0);
  assert.deepEqual(rig.sent, []);
});

test("a set with no probes still gets an empty probe map on load", () => {
  const rig = loaded("small-mixed");
  assert.deepEqual(rig.loaded[1], { schema_version: "0.2.0", type: "probe_map", entries: [] });
});

test("load logs a probe inside a rack", () => {
  const rig = loaded("probes");
  assert.equal(rig.logs.length, 1);
  assert.match(rig.logs[0] ?? "", /tracks 2 devices 0 chains 0 devices 1/);
});

test("every parameter in the snapshot has one value observer", () => {
  const rig = loaded("small-mixed");
  let parameters = 0;
  for (const track of rig.base.tracks) {
    parameters += 2 + track.sends.length;
    for (const device of track.devices) parameters += device.parameters.length;
  }
  const values = rig.fake.active().filter((o) => o.property === "value");
  assert.equal(values.length, parameters);
  assert.equal(new Set(values.map((o) => o.node)).size, parameters, "one per parameter");
});

// ---- Patch cases -----------------------------------------------------------------------------

interface Case {
  name: string;
  tree: string;
  change: (fake: FakeLive) => void;
  /** The exact operations, where the case pins them. */
  operations?: PatchOperation[];
}

const ROUTING = (property: string, name: string): string =>
  JSON.stringify({ [property]: { display_name: name, identifier: 7 } });

const CASES: Case[] = [
  {
    name: "parameter-value",
    tree: "small-mixed",
    change: (fake) => {
      fake.change(KICK_GAIN, "value", 0.75, "+6.00 dB");
    },
    operations: [
      { op: "replace", path: "/tracks/1/devices/0/parameters/2/value", value: 0.75 },
      { op: "replace", path: "/tracks/1/devices/0/parameters/2/display", value: "+6.00 dB" },
    ],
  },
  {
    name: "volume",
    tree: "small-mixed",
    change: (fake) => {
      fake.change("live_set tracks 3 mixer_device volume", "value", 0.6, "-4.2 dB");
    },
  },
  {
    name: "pan",
    tree: "small-mixed",
    change: (fake) => {
      fake.change("live_set tracks 3 mixer_device panning", "value", -0.5, "25L");
    },
  },
  {
    name: "send-level",
    tree: "small-mixed",
    change: (fake) => {
      fake.change("live_set tracks 1 mixer_device sends 1", "value", 0.3, "-20.0 dB");
    },
  },
  {
    name: "mute",
    tree: "small-mixed",
    change: (fake) => {
      fake.change("live_set tracks 3", "mute", 1);
    },
    operations: [{ op: "replace", path: "/tracks/3/mixer/mute", value: true }],
  },
  {
    name: "solo",
    tree: "small-mixed",
    change: (fake) => {
      fake.change("live_set tracks 4", "solo", 1);
    },
  },
  {
    name: "return-mute",
    tree: "small-mixed",
    change: (fake) => {
      fake.change("live_set return_tracks 1", "mute", 1);
    },
  },
  {
    name: "rename-track",
    tree: "small-mixed",
    change: (fake) => {
      fake.change("live_set tracks 3", "name", "Piano");
    },
  },
  {
    name: "rename-group",
    tree: "small-mixed",
    change: (fake) => {
      fake.change("live_set tracks 0", "name", "Kit");
    },
  },
  {
    name: "rename-return",
    tree: "small-mixed",
    change: (fake) => {
      fake.change("live_set return_tracks 0", "name", "A-Hall");
    },
  },
  {
    name: "routing",
    tree: "small-mixed",
    change: (fake) => {
      fake.change("live_set tracks 3", "output_routing_type", ROUTING("output_routing_type", "Ext. Out"));
      fake.change("live_set tracks 3", "output_routing_channel", ROUTING("output_routing_channel", "3/4"));
    },
  },
  {
    name: "ungroup",
    tree: "small-mixed",
    change: (fake) => {
      fake.node("live_set tracks 2").is_grouped = 0;
      fake.change("live_set tracks 2", "group_track", ["id", 0]);
    },
  },
  {
    name: "tempo",
    tree: "small-mixed",
    change: (fake) => {
      fake.change("live_set", "tempo", 128);
    },
    operations: [{ op: "replace", path: "/set/tempo", value: 128 }],
  },
  {
    name: "loop",
    tree: "small-mixed",
    change: (fake) => {
      fake.change("live_set", "loop", 0);
      fake.change("live_set", "loop_start", 4);
      fake.change("live_set", "loop_length", 2);
    },
  },
  {
    name: "time-signature",
    tree: "small-mixed",
    change: (fake) => {
      fake.change("live_set", "signature_numerator", 7);
      fake.change("live_set", "signature_denominator", 8);
    },
  },
];

for (const c of CASES) {
  test(`patch case ${c.name}: one patch, and the patched snapshot equals a fresh read`, () => {
    const rig = loaded(c.tree);
    c.change(rig.fake);
    rig.scheduler.drain();
    const sent = patches(rig.sent);
    assert.equal(sent.length, 1, "one flush, one patch");
    const patch = sent[0];
    assert.ok(patch);
    assert.equal(patch.base_revision, 0);
    assert.equal(patch.revision, 1);
    if (c.operations) assert.deepEqual(ops(patch), c.operations);
    const expected = fresh(rig.fake);
    assert.notDeepEqual(expected, rig.base, "the case changes the snapshot");
    assert.deepEqual(applyPatch(rig.base, ops(patch)), expected);
    checkPatchFixture(c.tree, c.name, rig.base, patch.operations, expected);
  });
}

test("renaming a group or a return updates the references to it", () => {
  const group = loaded("small-mixed");
  group.fake.change("live_set tracks 0", "name", "Kit");
  group.scheduler.drain();
  const grouped = replay(group.base, group.sent).tracks.filter((t) => t.group_parent !== undefined);
  assert.ok(grouped.length > 0);
  for (const t of grouped) assert.equal(t.group_parent?.name, "Kit");

  const ret = loaded("small-mixed");
  ret.fake.change("live_set return_tracks 0", "name", "A-Hall");
  ret.scheduler.drain();
  for (const t of replay(ret.base, ret.sent).tracks) {
    for (const send of t.sends) {
      if (send.return_track.index === 0) assert.equal(send.return_track.name, "A-Hall");
    }
  }
});

test("a flush reads display strings on the observer's own object", () => {
  const rig = loaded("small-mixed");
  const before = rig.fake.recorded.length;
  rig.fake.change(KICK_GAIN, "value", 0.75, "+6.00 dB");
  rig.scheduler.drain();
  const during = rig.fake.recorded.slice(before);
  assert.deepEqual(
    during.filter((r) => r.name === "str_for_value").map((r) => [r.op, r.path, r.args]),
    [["observerCall", KICK_GAIN, [0.75]]],
  );
  assert.deepEqual(
    during.filter((r) => r.op === "set" || r.op === "call"),
    [],
    "no re-pointed reads or calls for a value change",
  );
});

// ---- Coalescing and revisions ----------------------------------------------------------------

test("changes within 100 ms give one patch and one revision, sent 100 ms after the first", () => {
  const rig = loaded("small-mixed");
  const t0 = rig.clock.time;
  rig.fake.change(KICK_GAIN, "value", 0.6, "+2.00 dB");
  rig.scheduler.runUntil(t0 + 30);
  rig.fake.change(KICK_GAIN, "value", 0.7, "+4.00 dB");
  rig.scheduler.runUntil(t0 + 60);
  rig.fake.change("live_set", "tempo", 90);
  rig.scheduler.runUntil(t0 + FLUSH_MS - 1);
  assert.deepEqual(rig.sent, [], "nothing before the flush");
  rig.scheduler.runUntil(t0 + FLUSH_MS);
  const first = patches(rig.sent);
  assert.equal(first.length, 1);
  assert.equal(first[0]?.revision, 1);
  assert.deepEqual(replay(rig.base, rig.sent), fresh(rig.fake));

  const t1 = t0 + 150;
  rig.scheduler.runUntil(t1);
  rig.fake.change(KICK_GAIN, "value", 0.75, "+6.00 dB");
  rig.scheduler.runUntil(t1 + FLUSH_MS);
  const all = patches(rig.sent);
  assert.equal(all.length, 2);
  assert.equal(all[1]?.base_revision, 1);
  assert.equal(all[1].revision, 2);
  assert.deepEqual(replay(rig.base, rig.sent), fresh(rig.fake));
});

test("a change undone before the flush sends nothing and keeps the revision", () => {
  const rig = loaded("small-mixed");
  rig.fake.change(KICK_GAIN, "value", 0.75, "+6.00 dB");
  rig.fake.change(KICK_GAIN, "value", 0.5);
  rig.scheduler.drain();
  assert.deepEqual(rig.sent, []);
  rig.fake.change("live_set", "tempo", 100);
  rig.scheduler.drain();
  assert.equal(patches(rig.sent)[0]?.revision, 1);
});

test("with no changes, no flush runs", () => {
  const rig = loaded("small-mixed");
  rig.scheduler.runUntil(rig.clock.time + 10_000);
  assert.deepEqual(rig.sent, []);
  assert.equal(rig.scheduler.pending, 0);
});

// ---- Probe map -------------------------------------------------------------------------------

test("a new tag sends the patch, then a new probe map", () => {
  const rig = loaded("probes");
  rig.fake.change("live_set tracks 0 devices 0 parameters 1", "value", 0.25, "262144");
  rig.scheduler.drain();
  assert.deepEqual(
    rig.sent.map((m) => m.type),
    ["snapshot_patch", "probe_map"],
  );
  const map = rig.sent[1] as ProbeMapMessage;
  assert.equal(map.entries[0]?.probe_tag, 262144);
});

test("renaming a probe's track sends a new probe map", () => {
  const rig = loaded("probes");
  rig.fake.change("live_set tracks 4", "name", "Dup C");
  rig.scheduler.drain();
  const map = rig.sent.find((m): m is ProbeMapMessage => m.type === "probe_map");
  assert.equal(map?.entries[3]?.track_ref.name, "Dup C");
});

test("a change that leaves the probe map as it was sends only the patch", () => {
  const rig = loaded("probes");
  rig.fake.change("live_set tracks 1 devices 0 parameters 1", "value", 0.5, "-10.0 dB");
  rig.scheduler.drain();
  assert.deepEqual(
    rig.sent.map((m) => m.type),
    ["snapshot_patch"],
  );
});

test("a tag that needs the fallback fires D2.tag_fallback once per flush", () => {
  const rig = loaded("probes");
  rig.fake.change("live_set tracks 0 devices 0 parameters 1", "value", 0.25, "Probe");
  rig.scheduler.drain();
  const codes = rig.sent.filter((m): m is DiagnosticMessage => m.type === "diagnostic").map((m) => m.code);
  assert.deepEqual(codes, ["D2.tag_fallback"]);
  const map = rig.sent.find((m): m is ProbeMapMessage => m.type === "probe_map");
  assert.equal(map?.entries[0]?.probe_tag, 262144);
});

// ---- Checks ----------------------------------------------------------------------------------

function diagnostics(messages: Message[], code: string): DiagnosticMessage[] {
  return messages.filter((m): m is DiagnosticMessage => m.type === "diagnostic" && m.code === code);
}

test("D7.flush_slow fires when a flush takes more than 50 ms", () => {
  const rig = loaded("small-mixed");
  rig.fake.costMs = 60;
  rig.fake.change(KICK_GAIN, "value", 0.75, "+6.00 dB");
  rig.scheduler.drain();
  const slow = diagnostics(rig.sent, "D7.flush_slow");
  assert.equal(slow.length, 1);
  assert.equal(slow[0]?.decision, 7);
  assert.equal(slow[0].limit, 50);
  assert.ok(Number(slow[0].observed) > 50);
});

test("a quick flush doesn't fire D7.flush_slow", () => {
  const rig = loaded("small-mixed");
  rig.fake.costMs = 1;
  rig.fake.change(KICK_GAIN, "value", 0.75, "+6.00 dB");
  rig.scheduler.drain();
  assert.deepEqual(diagnostics(rig.sent, "D7.flush_slow"), []);
});

/**
 * Fires perSecond value callbacks in each of `seconds` whole seconds, then one more in the
 * next second, running the scheduler as it goes.
 */
function burst(rig: Rig, perSecond: number, seconds: number): void {
  const start = Math.ceil(rig.clock.time / 1000) * 1000 + 1000;
  rig.scheduler.runUntil(start);
  for (let s = 0; s < seconds; s++) {
    for (let k = 0; k < perSecond; k++) {
      rig.scheduler.runUntil(start + s * 1000 + Math.floor((k * 999) / perSecond));
      rig.fake.change(KICK_GAIN, "value", k % 2 === 0 ? 0.75 : 0.5, k % 2 === 0 ? "+6.00 dB" : "0.00 dB");
    }
  }
  rig.scheduler.runUntil(start + seconds * 1000 + 10);
  rig.fake.change(KICK_GAIN, "value", 0.25, "-6.00 dB");
  rig.scheduler.drain();
}

test("D7.callback_rate fires after ten seconds over 1,000 callbacks a second", () => {
  const rig = loaded("small-mixed");
  burst(rig, 1001, 10);
  const rate = diagnostics(rig.sent, "D7.callback_rate");
  assert.equal(rate.length, 1);
  assert.equal(rate[0]?.decision, 7);
  assert.equal(rate[0].limit, 1000);
  assert.equal(rate[0].observed, 1001);
});

test("D7.callback_rate stays quiet at 1,000 a second, or for nine seconds", () => {
  const atLimit = loaded("small-mixed");
  burst(atLimit, 1000, 10);
  assert.deepEqual(diagnostics(atLimit.sent, "D7.callback_rate"), []);
  const short = loaded("small-mixed");
  burst(short, 1001, 9);
  assert.deepEqual(diagnostics(short.sent, "D7.callback_rate"), []);
});

test("the device still sets nothing and calls only str_for_value", () => {
  const rig = loaded("probes");
  for (const c of CASES.filter((k) => k.tree === "small-mixed").slice(0, 1)) c.change(rig.fake);
  rig.fake.change("live_set tracks 1 devices 0 parameters 1", "value", 0.5, "-10.0 dB");
  rig.fake.change("live_set", "tempo", 100);
  rig.scheduler.drain();
  assert.deepEqual(
    rig.fake.recorded.filter((r) => r.op === "set"),
    [],
  );
  for (const r of rig.fake.recorded.filter((c) => c.op === "call" || c.op === "observerCall")) {
    if (r.path === "live_app") continue;
    assert.equal(r.name, "str_for_value", `${r.path} ${r.name}`);
  }
});
