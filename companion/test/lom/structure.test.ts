// Structural changes (F7 goals.md Decision 7, plan Phase 5, phase-5.md 5d): adding, removing or
// reordering tracks and devices, a device's parameter list, and latencies in and out of racks.
// The changed track is re-read in slices and its observers registered again; a track list
// change re-reads everything. Each case gives one patch, the patched snapshot equals a fresh
// read, and the observers left are the ones a fresh load would register.
import assert from "node:assert/strict";
import { test } from "node:test";

import type { ProbeMapMessage } from "../../src/contracts";
import type { PatchOperation } from "../../src/lom/diff";
import { probeMap } from "../../src/lom/probes";
import { SLICE_BUDGET_MS } from "../../src/lom/snapshot";
import type { FakeLive, FakeNode } from "../fakes/fake-live";
import { applyPatch } from "../helpers/json-patch";
import { checkPatchFixture } from "../helpers/patches";
import { FLUSH_MS, diagnostics, fresh, loaded, ops, patches, quiet, replay } from "../helpers/rig";
import type { Rig } from "../helpers/rig";

// ---- Editing the fake tree -------------------------------------------------------------------

let nextId = 10_000;

/** A deep copy with fresh LOM ids, as Live gives a new or duplicated object. */
function copyNode(node: FakeNode, changes: FakeNode = {}): FakeNode {
  const renumber = (value: unknown): unknown => {
    if (Array.isArray(value)) return value.map(renumber);
    if (typeof value !== "object" || value === null) return value;
    const out: FakeNode = {};
    for (const [key, inner] of Object.entries(value as FakeNode)) {
      out[key] = key === "id" && typeof inner === "number" ? nextId++ : renumber(inner);
    }
    return out;
  };
  return { ...(renumber(node) as FakeNode), ...changes };
}

function children(fake: FakeLive, path: string, property: string): FakeNode[] {
  const list = fake.node(path)[property];
  assert.ok(Array.isArray(list), `${path} ${property} is a list`);
  return list as FakeNode[];
}

/** Edits a child list in place and fires its observers, as Live does. */
function edit(fake: FakeLive, path: string, property: string, change: (items: FakeNode[]) => void): void {
  change(children(fake, path, property));
  fake.fire(path, property);
}

// ---- Observer checks -------------------------------------------------------------------------

function keys(fake: FakeLive): string[] {
  return fake
    .active()
    .map((o) => `${o.path} | ${o.property}`)
    .sort();
}

function nodeAt(fake: FakeLive, path: string): FakeNode | undefined {
  try {
    return fake.node(path);
  } catch {
    return undefined;
  }
}

/** Every active observer is on the object its path names now, and they're the ones a fresh load registers. */
function assertObserversFresh(rig: Rig): void {
  for (const o of rig.fake.active()) {
    assert.ok(nodeAt(rig.fake, o.path) === o.node, `stale observer: ${o.path} ${o.property}`);
  }
  const other = loaded(JSON.parse(JSON.stringify(rig.fake.tree)) as FakeNode);
  assert.deepEqual(keys(rig.fake), keys(other.fake));
}

const SETS_NOTHING = (rig: Rig): void => {
  assert.deepEqual(
    rig.fake.recorded.filter((r) => r.op === "set"),
    [],
  );
  for (const r of rig.fake.recorded.filter((c) => c.op === "call" || c.op === "observerCall")) {
    if (r.path === "live_app") continue;
    assert.equal(r.name, "str_for_value", `${r.path} ${r.name}`);
  }
};

// ---- What's observed -------------------------------------------------------------------------

test("the set's track lists, each track's devices, and each device's name, latency and parameters are observed", () => {
  const rig = loaded("small-mixed");
  const have = new Set(keys(rig.fake));
  const want = ["live_set | tracks", "live_set | return_tracks"];
  for (const track of rig.fake
    .getChildren("live_set", "tracks")
    .concat(rig.fake.getChildren("live_set", "return_tracks"))
    .concat(["live_set master_track"])) {
    want.push(`${track} | devices`);
    for (const device of rig.fake.getChildren(track, "devices")) {
      for (const property of ["name", "latency_in_samples", "parameters"]) want.push(`${device} | ${property}`);
    }
  }
  for (const key of want) assert.ok(have.has(key), `observes ${key}`);
});

test("a rack observes its chains, each chain its devices, and each inner device its latency", () => {
  const rig = loaded("probes");
  const have = new Set(keys(rig.fake));
  const rack = "live_set tracks 3 devices 0";
  for (const key of [
    `${rack} | chains`,
    `${rack} chains 0 | devices`,
    `${rack} chains 1 | devices`,
    `${rack} chains 0 devices 0 | latency_in_samples`,
  ]) {
    assert.ok(have.has(key), `observes ${key}`);
  }
});

// ---- Patch cases -----------------------------------------------------------------------------

interface Case {
  name: string;
  tree: string;
  change: (fake: FakeLive) => void;
  /** The case changes the probe map, so a probe_map follows the patch. */
  probeMap?: boolean;
  /** The exact operations, where the case pins them. */
  operations?: PatchOperation[];
}

const CASES: Case[] = [
  {
    name: "add-device",
    tree: "small-mixed",
    change: (fake) => {
      const eq = fake.node("live_set tracks 1 devices 0");
      edit(fake, "live_set tracks 4", "devices", (d) => d.push(copyNode(eq)));
    },
  },
  {
    name: "remove-device",
    tree: "small-mixed",
    change: (fake) => {
      edit(fake, "live_set tracks 1", "devices", (d) => d.splice(0, 1));
    },
    operations: [{ op: "remove", path: "/tracks/1/devices/0" }],
  },
  {
    name: "rename-device",
    tree: "small-mixed",
    change: (fake) => {
      fake.change("live_set tracks 3 devices 0", "name", "Bass Simpler");
    },
    operations: [
      {
        op: "replace",
        path: "/tracks/3/devices/0/name",
        value: "Bass Simpler",
      },
    ],
  },
  {
    name: "device-parameters",
    tree: "small-mixed",
    change: (fake) => {
      const gain = fake.node("live_set tracks 1 devices 0 parameters 2");
      edit(fake, "live_set tracks 1 devices 0", "parameters", (p) => p.push(copyNode(gain, { name: "2 Gain A" })));
    },
  },
  {
    name: "add-track",
    tree: "small-mixed",
    change: (fake) => {
      const sub = fake.node("live_set tracks 4");
      edit(fake, "live_set", "tracks", (t) => t.splice(3, 0, copyNode(sub, { name: "Bass 2" })));
    },
  },
  {
    name: "remove-track",
    tree: "small-mixed",
    change: (fake) => {
      edit(fake, "live_set", "tracks", (t) => t.splice(3, 1));
    },
  },
  {
    name: "remove-return",
    tree: "small-mixed",
    change: (fake) => {
      for (const list of ["tracks", "return_tracks"]) {
        for (const track of fake.getChildren("live_set", list)) {
          children(fake, `${track} mixer_device`, "sends").splice(1, 1);
        }
      }
      edit(fake, "live_set", "return_tracks", (r) => r.splice(1, 1));
    },
  },
  {
    name: "reorder-device",
    tree: "probes",
    change: (fake) => {
      edit(fake, "live_set tracks 1", "devices", (d) => d.reverse());
    },
    probeMap: true,
  },
  {
    name: "latency",
    tree: "probes",
    change: (fake) => {
      fake.change("live_set tracks 1 devices 0", "latency_in_samples", 960);
    },
    probeMap: true,
    operations: [
      {
        op: "replace",
        path: "/tracks/1/devices/0/latency_samples",
        value: 960,
      },
    ],
  },
  {
    name: "rack-chain-latency",
    tree: "probes",
    change: (fake) => {
      fake.change("live_set tracks 3 devices 0 chains 0 devices 0", "latency_in_samples", 960);
    },
    probeMap: true,
    operations: [
      {
        op: "replace",
        path: "/tracks/3/devices/0/latency_samples",
        value: 960,
      },
    ],
  },
  {
    name: "rack-chain-add-device",
    tree: "probes",
    change: (fake) => {
      const comp = fake.node("live_set tracks 3 devices 0 chains 0 devices 0");
      edit(fake, "live_set tracks 3 devices 0 chains 1", "devices", (d) =>
        d.push(copyNode(comp, { latency_in_samples: 1024 })),
      );
    },
    probeMap: true,
    operations: [
      {
        op: "replace",
        path: "/tracks/3/devices/0/latency_samples",
        value: 1024,
      },
    ],
  },
  {
    name: "rack-add-chain",
    tree: "probes",
    change: (fake) => {
      const chain = fake.node("live_set tracks 3 devices 0 chains 0");
      const copy = copyNode(chain);
      const inner = (copy.devices as FakeNode[])[0];
      assert.ok(inner);
      inner.latency_in_samples = 2048;
      edit(fake, "live_set tracks 3 devices 0", "chains", (c) => c.push(copy));
    },
    probeMap: true,
    operations: [
      {
        op: "replace",
        path: "/tracks/3/devices/0/latency_samples",
        value: 2048,
      },
    ],
  },
];

for (const c of CASES) {
  test(`structural case ${c.name}: one patch, and the patched snapshot equals a fresh read`, () => {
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
    const types = rig.sent.map((m) => m.type).filter((t) => t !== "diagnostic");
    assert.deepEqual(types, c.probeMap ? ["snapshot_patch", "probe_map"] : ["snapshot_patch"]);
    if (c.probeMap) {
      const map = rig.sent.find((m): m is ProbeMapMessage => m.type === "probe_map");
      assert.ok(map);
      assert.deepEqual(map.entries, probeMap(expected, quiet()));
    }
    assertObserversFresh(rig);
    SETS_NOTHING(rig);
    checkPatchFixture(c.tree, c.name, rig.base, patch.operations, expected);
  });
}

// ---- Offsets ---------------------------------------------------------------------------------

function offsets(rig: Rig): (number | undefined)[] {
  const map = rig.sent.filter((m): m is ProbeMapMessage => m.type === "probe_map").pop();
  assert.ok(map, "a probe map was sent");
  return map.entries.map((e) => e.latency_offset_samples);
}

test("a latency change before a probe moves its offset", () => {
  const rig = loaded("probes");
  const before = (rig.loaded[1] as ProbeMapMessage).entries.map((e) => e.latency_offset_samples);
  rig.fake.change("live_set tracks 1 devices 0", "latency_in_samples", 960);
  rig.scheduler.drain();
  const after = offsets(rig);
  assert.equal(before[1], 480);
  assert.equal(after[1], 960);
});

test("a longer chain in a rack moves the offset of the probe after it", () => {
  const rig = loaded("probes");
  rig.fake.change("live_set tracks 3 devices 0 chains 0 devices 0", "latency_in_samples", 960);
  rig.scheduler.drain();
  assert.equal(offsets(rig)[2], 960);
});

// ---- Observers follow the change -------------------------------------------------------------

test("after a device is removed, its track's values flush to their new places", () => {
  const rig = loaded("probes");
  edit(rig.fake, "live_set tracks 1", "devices", (d) => d.splice(0, 1));
  rig.scheduler.drain();
  rig.fake.change("live_set tracks 1 devices 0 parameters 1", "value", 0.25, "262144");
  rig.scheduler.drain();
  const sent = patches(rig.sent);
  assert.equal(sent.length, 2);
  const second = sent[1];
  assert.ok(second);
  assert.deepEqual(
    ops(second).map((o) => o.path),
    ["/tracks/1/devices/0/parameters/1/value", "/tracks/1/devices/0/parameters/1/display"],
  );
  assert.deepEqual(replay(rig.base, rig.sent), fresh(rig.fake));
});

test("after a track is added, the tracks after it flush to their new places", () => {
  const rig = loaded("small-mixed");
  const sub = rig.fake.node("live_set tracks 4");
  edit(rig.fake, "live_set", "tracks", (t) => t.splice(3, 0, copyNode(sub, { name: "Bass 2" })));
  rig.scheduler.drain();
  // Keys was track 3 and is now track 4; Sub was 4 and is now 5.
  rig.fake.change("live_set tracks 4 mixer_device volume", "value", 0.6, "-4.2 dB");
  rig.fake.change("live_set tracks 5", "name", "Sub Bass");
  rig.scheduler.drain();
  const second = patches(rig.sent)[1];
  assert.ok(second);
  assert.deepEqual(
    ops(second)
      .map((o) => o.path)
      .sort(),
    ["/tracks/4/mixer/volume/display", "/tracks/4/mixer/volume/value", "/tracks/5/track_ref/name"],
  );
  assert.deepEqual(replay(rig.base, rig.sent), fresh(rig.fake));
});

test("a removed device's observers are released", () => {
  const rig = loaded("small-mixed");
  const eq = rig.fake.node("live_set tracks 1 devices 0");
  edit(rig.fake, "live_set tracks 1", "devices", (d) => d.splice(0, 1));
  rig.scheduler.drain();
  assert.deepEqual(
    rig.fake.active().filter((o) => o.node === eq || (eq.parameters as FakeNode[]).includes(o.node)),
    [],
  );
});

// ---- What a structural flush reads -----------------------------------------------------------

/** The track a recorded path is under, as "tracks 3", "return_tracks 0" or "master_track". */
function trackOf(path: string): string | undefined {
  const m = /^live_set (tracks \d+|return_tracks \d+|master_track)/.exec(path);
  return m?.[1];
}

test("a device list change re-reads only its track", () => {
  const rig = loaded("small-mixed");
  const start = rig.fake.recorded.length;
  const eq = rig.fake.node("live_set tracks 1 devices 0");
  edit(rig.fake, "live_set tracks 4", "devices", (d) => d.push(copyNode(eq)));
  rig.scheduler.drain();
  const touched = new Set(
    rig.fake.recorded
      .slice(start)
      .filter((r) => r.op !== "release")
      .map((r) => trackOf(r.path))
      .filter((t) => t !== undefined),
  );
  assert.deepEqual([...touched], ["tracks 4"]);
});

test("a track list change re-reads every track", () => {
  const rig = loaded("small-mixed");
  const start = rig.fake.recorded.length;
  edit(rig.fake, "live_set", "tracks", (t) => t.splice(3, 1));
  rig.scheduler.drain();
  const named = new Set(
    rig.fake.recorded
      .slice(start)
      .filter((r) => r.op === "get" && r.name === "name")
      .map((r) => r.path),
  );
  for (const track of rig.fake
    .getChildren("live_set", "tracks")
    .concat(rig.fake.getChildren("live_set", "return_tracks"))
    .concat(["live_set master_track"])) {
    assert.ok(named.has(track), `re-read ${track}`);
  }
});

test("a structural re-read runs in slices", () => {
  const rig = loaded("small-mixed");
  rig.fake.costMs = 0.1;
  const from = rig.scheduler.sliceMs.length;
  edit(rig.fake, "live_set", "tracks", (t) => t.splice(3, 1));
  rig.scheduler.drain();
  const slices = rig.scheduler.sliceMs.slice(from);
  assert.ok(slices.length > 5, `${String(slices.length)} slices`);
  // One unit of work past the budget: a track header with its observers.
  for (const ms of slices) assert.ok(ms <= SLICE_BUDGET_MS + 2, `a slice took ${String(ms)} ms`);
  assert.deepEqual(replay(rig.base, rig.sent), fresh(rig.fake));
});

test("D7.flush_slow counts a structural flush's slices, not the waits between them", () => {
  const rig = loaded("small-mixed");
  rig.fake.costMs = 0.5;
  const from = rig.scheduler.sliceMs.length;
  const t0 = rig.clock.time;
  edit(rig.fake, "live_set", "tracks", (t) => t.splice(3, 1));
  // Max is busy for 10 ms between slices.
  while (rig.scheduler.pending > 0) {
    rig.clock.time += 10;
    rig.scheduler.runUntil(rig.clock.time);
  }
  const wall = rig.clock.time - t0 - FLUSH_MS;
  const work = rig.scheduler.sliceMs.slice(from).reduce((a, b) => a + b, 0);
  const slow = diagnostics(rig.sent, "D7.flush_slow");
  assert.equal(slow.length, 1);
  assert.ok(
    Math.abs(Number(slow[0]?.observed) - work) <= 1,
    `observed ${String(slow[0]?.observed)}, work ${String(work)}`,
  );
  assert.ok(work < wall, "the waits are left out");
});

// ---- Timing ----------------------------------------------------------------------------------

test("a value change and a structural change in one window give one patch", () => {
  const rig = loaded("small-mixed");
  rig.fake.change("live_set tracks 1 devices 0 parameters 2", "value", 0.75, "+6.00 dB");
  const eq = rig.fake.node("live_set tracks 1 devices 0");
  edit(rig.fake, "live_set tracks 4", "devices", (d) => d.push(copyNode(eq)));
  rig.scheduler.drain();
  assert.equal(patches(rig.sent).length, 1);
  assert.deepEqual(replay(rig.base, rig.sent), fresh(rig.fake));
});

test("a change during a structural re-read goes to the next flush", () => {
  const rig = loaded("small-mixed");
  rig.fake.costMs = 0.1;
  const volume = "live_set tracks 0 mixer_device volume";
  edit(rig.fake, "live_set", "tracks", (t) => t.splice(3, 1));
  const start = rig.fake.recorded.length;
  const reread = (): boolean =>
    rig.fake.recorded.slice(start).some((r) => r.op === "get" && r.path === volume && r.name === "value");
  // Run until the re-read has passed track 0's volume, but hasn't finished.
  while (!reread()) {
    assert.ok(rig.scheduler.pending > 0, "the re-read reads track 0's volume");
    rig.scheduler.runUntil(rig.clock.time + 1);
  }
  assert.deepEqual(patches(rig.sent), [], "the re-read is still running");
  rig.fake.change(volume, "value", 0.6, "-4.2 dB");
  rig.scheduler.drain();
  const sent = patches(rig.sent);
  assert.equal(sent.length, 2);
  const second = sent[1];
  assert.ok(second);
  assert.deepEqual(
    ops(second).map((o) => o.path),
    ["/tracks/0/mixer/volume/value", "/tracks/0/mixer/volume/display"],
  );
  assert.deepEqual(replay(rig.base, rig.sent), fresh(rig.fake));
});
