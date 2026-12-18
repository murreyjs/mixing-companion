// Device-protocol messages as JSON text (F7 plan Phase 4). Chunking comes in Phase 7.
import type { JsonPatch, Snapshot, SnapshotMessage, SnapshotPatchMessage } from "../contracts";

import type { Diagnostics } from "./diagnostics";
import type { PatchOperation } from "./diff";
import { DEVICE_PROTOCOL_VERSION } from "./protocol";

export { DEVICE_PROTOCOL_VERSION };
/** D8.snapshot_large fires above this many bytes of JSON. */
export const SNAPSHOT_LARGE_BYTES = 1048576;

/** UTF-8 length of a string, without TextEncoder (ES5). A lone surrogate counts as U+FFFD. */
export function utf8Length(text: string): number {
  let bytes = 0;
  for (let i = 0; i < text.length; i++) {
    const code = text.charCodeAt(i);
    if (code < 0x80) {
      bytes += 1;
    } else if (code < 0x800) {
      bytes += 2;
    } else if (code >= 0xd800 && code <= 0xdbff && i + 1 < text.length) {
      const low = text.charCodeAt(i + 1);
      if (low >= 0xdc00 && low <= 0xdfff) {
        bytes += 4;
        i += 1;
      } else {
        bytes += 3;
      }
    } else {
      bytes += 3;
    }
  }
  return bytes;
}

/** The snapshot message as JSON text. Reports D8.snapshot_large. */
export function encodeSnapshot(snapshot: Snapshot, revision: number, diagnostics: Diagnostics): string {
  const message: SnapshotMessage = {
    schema_version: DEVICE_PROTOCOL_VERSION,
    type: "snapshot",
    revision,
    snapshot,
  };
  const json = JSON.stringify(message);
  const bytes = utf8Length(json);
  if (bytes > SNAPSHOT_LARGE_BYTES) {
    diagnostics.report({
      code: "D8.snapshot_large",
      decision: 8,
      severity: "warn",
      observed: bytes,
      limit: SNAPSHOT_LARGE_BYTES,
      detail: String(snapshot.tracks.length) + " tracks, revision " + String(revision),
    });
  }
  return json;
}

/** The snapshot_patch message from baseRevision to baseRevision + 1, as JSON text. */
export function encodePatch(baseRevision: number, operations: PatchOperation[]): string {
  const message: SnapshotPatchMessage = {
    schema_version: DEVICE_PROTOCOL_VERSION,
    type: "snapshot_patch",
    base_revision: baseRevision,
    revision: baseRevision + 1,
    // The generated type narrows an operation's value to an object; any JSON value is valid.
    operations: operations as unknown as JsonPatch,
  };
  return JSON.stringify(message);
}
