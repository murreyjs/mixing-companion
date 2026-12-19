// A loaded companion over a fake tree, for the observer and patch tests (F7 plan Phase 5).
import assert from "node:assert/strict";

import type {
  DiagnosticMessage,
  ProbeMapMessage,
  Snapshot,
  SnapshotMessage,
  SnapshotPatchMessage,
} from "../../src/contracts";
import { Companion } from "../../src/lom/device";
import { Diagnostics } from "../../src/lom/diagnostics";
import type { PatchOperation } from "../../src/lom/diff";
import { readOnly } from "../../src/lom/readonly";
import { readSnapshot } from "../../src/lom/snapshot";
import { FakeClock, FakeLive, FakeScheduler } from "../fakes/fake-live";
import type { FakeNode } from "../fakes/fake-live";
import { applyPatch } from "./json-patch";
import { DEVICE_MESSAGE_SCHEMA, schemaErrors } from "./schemas";

export type Message = SnapshotMessage | SnapshotPatchMessage | ProbeMapMessage | DiagnosticMessage;

/** The flush runs this long after the first change (phase-5.md). */
export const FLUSH_MS = 100;

export interface Rig {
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

/** Loads a companion over a fake tree, by fixture name or as a tree, and runs the load to the end. */
export function loaded(tree: string | FakeNode): Rig {
  const clock = new FakeClock();
  clock.time = 1_000_000;
  const fake = typeof tree === "string" ? FakeLive.load(tree, clock) : new FakeLive(tree, clock);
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
  return {
    fake,
    clock,
    scheduler,
    companion,
    logs,
    sent: all,
    loaded: loadedMessages,
    base: first.snapshot,
  };
}

export function quiet(): Diagnostics {
  return new Diagnostics(
    () => 0,
    () => undefined,
  );
}

/** A fresh full read of the fake's tree as it is now. */
export function fresh(fake: FakeLive): Snapshot {
  return readSnapshot(readOnly(fake), quiet());
}

export function patches(messages: Message[]): SnapshotPatchMessage[] {
  return messages.filter((m): m is SnapshotPatchMessage => m.type === "snapshot_patch");
}

export function ops(message: SnapshotPatchMessage): PatchOperation[] {
  return message.operations as unknown as PatchOperation[];
}

/** Applies every patch in order, checking that each one follows the last. */
export function replay(base: Snapshot, messages: Message[]): Snapshot {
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

export function diagnostics(messages: Message[], code: string): DiagnosticMessage[] {
  return messages.filter((m): m is DiagnosticMessage => m.type === "diagnostic" && m.code === code);
}
