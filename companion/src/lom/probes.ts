// The probe map (F7 goals.md Decisions 2, 3 and 5, plan Phase 5). Built from a snapshot alone:
// the snapshot holds each device's effective latency, so the map needs no Live reads. Plain
// objects only: [js] is ES5 (ADR-007).
import type { ProbeMapMessage, Snapshot } from "../contracts";

import type { Diagnostics } from "./diagnostics";

export type ProbeMapEntry = ProbeMapMessage["entries"][number];
type Parameter = Snapshot["tracks"][number]["mixer"]["volume"];

/** The parameter that marks a probe (Decision 3). */
export const PROBE_PARAMETER = "Probe ID";
/** The largest 20-bit tag. */
export const MAX_TAG = 1048575;

/**
 * Decision 2: the display string if it's a tag, otherwise the value, scaled when Live gives the
 * parameter a 0 to 1 range. Reports D2.tag_fallback when the value is used. Undefined if
 * neither gives a tag.
 */
export function decodeTag(parameter: Parameter, diagnostics: Diagnostics, detail: string): number | undefined {
  throw new Error("not implemented: decodeTag(" + parameter.name + ", " + detail + ")" + typeof diagnostics);
}

/** One entry per top-level plug-in with a Probe ID parameter, in track and chain order. */
export function probeMap(snapshot: Snapshot, diagnostics: Diagnostics): ProbeMapEntry[] {
  throw new Error("not implemented: probeMap of " + String(snapshot.tracks.length) + " tracks" + typeof diagnostics);
}

/** The probe_map message for these entries. */
export function probeMapMessage(entries: ProbeMapEntry[]): ProbeMapMessage {
  throw new Error("not implemented: probeMapMessage of " + String(entries.length));
}
