// Device-protocol messages as JSON text (F7 plan Phase 4). Chunking comes in Phase 7.
import { notImplemented } from "./stub";
import type { Snapshot } from "../contracts";

import type { Diagnostics } from "./diagnostics";

export const DEVICE_PROTOCOL_VERSION = "0.2.0";
/** D8.snapshot_large fires above this many bytes of JSON. */
export const SNAPSHOT_LARGE_BYTES = 1048576;

/** UTF-8 length of a string, without TextEncoder (ES5). */
export function utf8Length(text: string): number {
  throw notImplemented("utf8Length", text);
}

/** The snapshot message as JSON text. Reports D8.snapshot_large. */
export function encodeSnapshot(snapshot: Snapshot, revision: number, diagnostics: Diagnostics): string {
  throw notImplemented("encodeSnapshot", snapshot, diagnostics, revision);
}
