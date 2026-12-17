// Reads a full snapshot from the Live API (F7 goals.md Decisions 5, 6 and 7, plan Phase 4).
import { notImplemented } from "./stub";
import type { Snapshot } from "../contracts";

import type { Diagnostics } from "./diagnostics";
import type { LiveApi, Scheduler } from "./live";

export const SNAPSHOT_SCHEMA_VERSION = "0.2.0";
/** Work per Task slice, so Max's thread never blocks for long (Decision 7). */
export const SLICE_BUDGET_MS = 5;
/** D7.full_read_slow fires above this, from the first slice to the last. */
export const FULL_READ_SLOW_MS = 20000;

/** A full read as a resumable job: each step() does one small unit of work. */
export interface FullRead {
  /** Does one unit of work. Returns true once the read is complete. */
  step(): boolean;
  /** The finished snapshot. Throws if the read isn't complete. */
  snapshot(): Snapshot;
}

export function startFullRead(live: LiveApi, diagnostics: Diagnostics): FullRead {
  throw notImplemented("startFullRead", live, diagnostics);
}

/** Reads the whole snapshot in one pass. */
export function readSnapshot(live: LiveApi, diagnostics: Diagnostics): Snapshot {
  throw notImplemented("readSnapshot", live, diagnostics);
}

/** Reads the snapshot in slices of budgetMs, then calls done. */
export function readSliced(
  live: LiveApi,
  scheduler: Scheduler,
  diagnostics: Diagnostics,
  budgetMs: number,
  done: (snapshot: Snapshot) => void,
): void {
  throw notImplemented("readSliced", live, scheduler, diagnostics, budgetMs, done);
}
