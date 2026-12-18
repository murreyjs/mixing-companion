// The companion device's [js] side, independent of Max's globals so it runs under Node.
// main.ts wires it to LiveAPI, Task and outlet.
//
// On load it reads the set in slices, registering observers as it goes, and sends the snapshot
// at revision 0 and the probe map. After that, each change schedules a flush 100 ms later. The
// flush re-reads what changed, diffs only those parts against the last sent copy, and sends one
// snapshot_patch, then a probe_map if the entries changed (F7 goals.md Decision 7, phase-5.md).
import type { Snapshot, TrackRef } from "../contracts";

import { Diagnostics } from "./diagnostics";
import { diff } from "./diff";
import type { PatchOperation } from "./diff";
import type { LiveApi, Scheduler } from "./live";
import { encodePatch, encodeSnapshot } from "./messages";
import { Observation } from "./observe";
import type { Dirty, ParameterPlace } from "./observe";
import { probeMap, probeMapMessage } from "./probes";
import { readOnly } from "./readonly";
import {
  SLICE_BUDGET_MS,
  readGroupId,
  readName,
  readRouting,
  readSetInfo,
  readSliced,
  readSwitches,
  text,
} from "./snapshot";
import { checkVersions } from "./versions";
import type { Versions } from "./versions";

type Track = Snapshot["tracks"][number];
type Parameter = Track["mixer"]["volume"];

/** The flush runs this long after the first change it carries (Decision 7). */
export const FLUSH_DELAY_MS = 100;
/** D7.flush_slow fires above this. */
export const FLUSH_SLOW_MS = 50;

function clone<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T;
}

function parameterAt(snapshot: Snapshot, place: ParameterPlace): Parameter | undefined {
  const track = snapshot.tracks[place.track];
  if (track === undefined) return undefined;
  if (place.kind === "volume") return track.mixer.volume;
  if (place.kind === "pan") return track.mixer.pan;
  if (place.kind === "send") return track.sends[place.index]?.level;
  return track.devices[place.index]?.parameters[place.parameter];
}

function copyRef(ref: TrackRef): TrackRef {
  return { lom_id: ref.lom_id, index: ref.index, name: ref.name };
}

/** Rebuilds group_parent and sends' return_track from the track refs they point at. */
function resolveRefs(snapshot: Snapshot): void {
  const songById: { [id: string]: TrackRef } = {};
  const returns: TrackRef[] = [];
  for (const track of snapshot.tracks) {
    if (track.kind === "return") returns[track.track_ref.index] = track.track_ref;
    else if (track.kind !== "master") songById[String(track.track_ref.lom_id)] = track.track_ref;
  }
  for (const track of snapshot.tracks) {
    if (track.group_parent !== undefined) {
      const group = songById[String(track.group_parent.lom_id)];
      if (group !== undefined) track.group_parent = copyRef(group);
    }
    for (const send of track.sends) {
      const ret = returns[send.return_track.index];
      if (ret !== undefined) send.return_track = copyRef(ret);
    }
  }
}

export class Companion {
  readonly diagnostics: Diagnostics;
  /** Live's and Max's versions, read on load. The hello message (Phase 7) carries them. */
  versions: Versions | undefined;
  private readonly live: LiveApi;
  private readonly observation: Observation;
  /** The device's current view of the set, and the copy the service last received. */
  private working: Snapshot | undefined;
  private sent: Snapshot | undefined;
  private revision = 0;
  private probeMapJson = "";
  private flushScheduled = false;

  constructor(
    live: LiveApi,
    private readonly scheduler: Scheduler,
    private readonly send: (json: string) => void,
    private readonly maxVersion: string,
    /** A line for the Max console. */
    private readonly log: (line: string) => void = () => undefined,
  ) {
    // The only way src/lom reaches Live (REQ-4).
    this.live = readOnly(live);
    this.diagnostics = new Diagnostics(
      () => scheduler.now(),
      (message) => {
        send(JSON.stringify(message));
      },
      (fn, delayMs) => {
        scheduler.later(fn, delayMs);
      },
    );
    this.observation = new Observation(
      this.live,
      () => scheduler.now(),
      this.diagnostics,
      () => {
        this.scheduleFlush();
      },
    );
  }

  /** On load (live.thisdevice's bang): reads the set in slices and sends a snapshot at revision 0. */
  load(): void {
    this.versions = checkVersions(this.live, this.maxVersion, this.diagnostics);
    readSliced(
      this.live,
      this.scheduler,
      this.diagnostics,
      SLICE_BUDGET_MS,
      (snapshot) => {
        this.loaded(snapshot);
      },
      this.log,
      this.observation,
    );
  }

  private loaded(snapshot: Snapshot): void {
    this.working = snapshot;
    this.sent = clone(snapshot);
    this.revision = 0;
    this.send(encodeSnapshot(snapshot, 0, this.diagnostics));
    this.sendProbeMap(snapshot, true);
    // Changes between the read's slices are already marked.
    if (this.observation.hasDirty()) this.scheduleFlush();
  }

  private scheduleFlush(): void {
    if (this.working === undefined || this.flushScheduled) return;
    this.flushScheduled = true;
    this.scheduler.later(() => {
      this.flushScheduled = false;
      this.flush();
    }, FLUSH_DELAY_MS);
  }

  private flush(): void {
    const working = this.working;
    const sent = this.sent;
    if (working === undefined || sent === undefined) return;
    const start = this.scheduler.now();
    const changed = this.apply(working, this.observation.take());
    const operations: PatchOperation[] = [];
    if (changed.set) {
      operations.push(...diff(sent.set, working.set, "/set"));
      sent.set = clone(working.set);
    }
    for (let i = 0; i < working.tracks.length; i++) {
      if (changed.allTracks || changed.tracks[i] === true) {
        operations.push(...diff(sent.tracks[i], working.tracks[i], "/tracks/" + String(i)));
        sent.tracks[i] = clone(working.tracks[i] as Track);
      }
    }
    if (operations.length > 0) {
      this.send(encodePatch(this.revision, operations));
      this.revision += 1;
      this.sendProbeMap(working, false);
    }
    const elapsed = this.scheduler.now() - start;
    if (elapsed > FLUSH_SLOW_MS) {
      this.diagnostics.report({
        code: "D7.flush_slow",
        decision: 7,
        severity: "warn",
        observed: Math.round(elapsed),
        limit: FLUSH_SLOW_MS,
        detail: String(operations.length) + " operations",
      });
    }
  }

  /** Writes what changed into working. Returns which parts may differ from the sent copy. */
  private apply(working: Snapshot, dirty: Dirty): { set: boolean; tracks: boolean[]; allTracks: boolean } {
    const changed = { set: false, tracks: [] as boolean[], allTracks: false };
    for (const change of dirty.values) {
      const parameter = parameterAt(working, change.place);
      if (parameter === undefined || parameter.value === change.value) continue;
      parameter.value = change.value;
      // On the observer's own object, with no re-pointing (Decision 7, refinement 2).
      parameter.display = text(change.observer.call("str_for_value", change.value));
      changed.tracks[change.place.track] = true;
    }
    for (const header of dirty.headers) {
      const track = working.tracks[header.position];
      if (track === undefined) continue;
      this.rereadHeader(working, track, header.path, header.list);
      // A name also appears in other tracks' group_parent and sends. Renames are rare, so every
      // track is diffed rather than tracking which ones refer to this one.
      changed.allTracks = true;
    }
    if (dirty.headers.length > 0) resolveRefs(working);
    if (dirty.set) {
      working.set = readSetInfo(this.live);
      changed.set = true;
    }
    return changed;
  }

  private rereadHeader(working: Snapshot, track: Track, path: string, list: string): void {
    track.track_ref.name = readName(this.live, path);
    if (list === "master") return;
    track.output_routing = readRouting(this.live, this.diagnostics, path);
    const switches = readSwitches(this.live, path);
    track.mixer.mute = switches.mute;
    track.mixer.solo = switches.solo;
    if (list !== "song") return;
    const groupId = readGroupId(this.live, path);
    let group: TrackRef | undefined;
    for (const other of working.tracks) {
      if (other.kind !== "return" && other.kind !== "master" && other.track_ref.lom_id === groupId) {
        group = other.track_ref;
      }
    }
    if (group === undefined) delete track.group_parent;
    else track.group_parent = copyRef(group);
  }

  /** Sends the probe map on load, and afterwards when its entries change. */
  private sendProbeMap(snapshot: Snapshot, always: boolean): void {
    const message = probeMapMessage(probeMap(snapshot, this.diagnostics));
    const json = JSON.stringify(message);
    if (!always && json === this.probeMapJson) return;
    this.probeMapJson = json;
    this.send(json);
  }
}
