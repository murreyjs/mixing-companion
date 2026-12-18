// The probe map (F7 goals.md Decisions 2, 3 and 5, plan Phase 5). Built from a snapshot alone:
// the snapshot holds each device's effective latency, so the map needs no Live reads. Plain
// objects only: [js] is ES5 (ADR-007).
import type { ProbeMapMessage, Snapshot } from "../contracts";

import type { Diagnostics } from "./diagnostics";
import { DEVICE_PROTOCOL_VERSION } from "./protocol";

export type ProbeMapEntry = ProbeMapMessage["entries"][number];
type Device = Snapshot["tracks"][number]["devices"][number];
type Parameter = Snapshot["tracks"][number]["mixer"]["volume"];

/** The parameter that marks a probe (Decision 3). */
export const PROBE_PARAMETER = "Probe ID";
/** The largest 20-bit tag. */
export const MAX_TAG = 1048575;

/** A display string of only digits, as JUCE writes the tag. */
const DIGITS = /^[0-9]+$/;

function isTag(tag: number): boolean {
  return tag >= 0 && tag <= MAX_TAG;
}

/**
 * Decision 2: the display string if it's a tag, otherwise the value, scaled when Live gives the
 * parameter a 0 to 1 range. Reports D2.tag_fallback when the value is used. Undefined if
 * neither gives a tag.
 */
export function decodeTag(parameter: Parameter, diagnostics: Diagnostics, detail: string): number | undefined {
  if (DIGITS.test(parameter.display)) {
    const tag = Number(parameter.display);
    if (isTag(tag)) return tag;
  }
  diagnostics.report({
    code: "D2.tag_fallback",
    decision: 2,
    severity: "warn",
    observed: parameter.display,
    limit: "an integer from 0 to " + String(MAX_TAG),
    detail,
  });
  const tag = Math.round(parameter.max <= 1 ? parameter.value * MAX_TAG : parameter.value);
  return isTag(tag) ? tag : undefined;
}

function isPlugIn(device: Device): boolean {
  return device.device_type === "vst3" || device.device_type === "au";
}

function probeParameter(device: Device): Parameter | undefined {
  if (!isPlugIn(device)) return undefined;
  for (const parameter of device.parameters) {
    if (parameter.name === PROBE_PARAMETER) return parameter;
  }
  return undefined;
}

/** One entry per top-level plug-in with a Probe ID parameter, in track and chain order. */
export function probeMap(snapshot: Snapshot, diagnostics: Diagnostics): ProbeMapEntry[] {
  const entries: ProbeMapEntry[] = [];
  for (const track of snapshot.tracks) {
    // Decision 5: the effective latency of every device before the probe.
    let offset = 0;
    for (const device of track.devices) {
      const parameter = probeParameter(device);
      if (parameter !== undefined) {
        const detail = track.track_ref.name + ", chain " + String(device.chain_index);
        const tag = decodeTag(parameter, diagnostics, detail);
        if (tag !== undefined) {
          entries.push({
            probe_tag: tag,
            track_ref: track.track_ref,
            chain_index: device.chain_index,
            latency_offset_samples: offset,
          });
        }
      }
      offset += device.latency_samples ?? 0;
    }
  }
  return entries;
}

/** The probe_map message for these entries. */
export function probeMapMessage(entries: ProbeMapEntry[]): ProbeMapMessage {
  return { schema_version: DEVICE_PROTOCOL_VERSION, type: "probe_map", entries };
}
