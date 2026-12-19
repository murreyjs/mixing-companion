// Reads a full snapshot from the Live API (F7 goals.md Decisions 5, 6 and 7, plan Phase 4).
//
// The read is a queue of small steps, run in order. A step reads a handful of properties and
// may queue more steps (a track's header queues its mixer and devices, a device its
// parameters), so a Task slice can stop between any two of them. Each step writes into objects
// the snapshot already holds, and the queue's order keeps lists in Live's order. Everything is
// read by path. Plain objects and arrays only: [js] is ES5 (ADR-007).
import type { Snapshot, TrackRef } from "../contracts";

import { AU_CLASS, VST_CLASS, deviceType } from "./classes";
import type { Diagnostics } from "./diagnostics";
import type { LiveApi, LiveValue, Scheduler } from "./live";
import type { TrackList, Watcher } from "./observe";
import { NO_WATCHER } from "./observe";
import { PROBE_PARAMETER } from "./probes";

export const SNAPSHOT_SCHEMA_VERSION = "0.2.0";
/** Work per Task slice, so Max's thread never blocks for long (Decision 7). */
export const SLICE_BUDGET_MS = 5;
/** D7.full_read_slow fires above this, from the first slice to the last. */
export const FULL_READ_SLOW_MS = 20000;

type Track = Snapshot["tracks"][number];
type Device = Track["devices"][number];
type Parameter = Track["mixer"]["volume"];
type Kind = Track["kind"];
type Routing = Track["output_routing"];

/** A full read as a resumable job: each step() does one small unit of work. */
export interface FullRead {
  /** Does one unit of work. Returns true once the read is complete. */
  step(): boolean;
  /** The finished snapshot. Throws if the read isn't complete. */
  snapshot(): Snapshot;
}

export function text(values: LiveValue[]): string {
  return values.join(" ");
}

function num(values: LiveValue[]): number {
  return Number(values[0]);
}

function flag(values: LiveValue[]): boolean {
  return Number(values[0]) !== 0;
}

/** The song's tempo, time signature and loop. */
export function readSetInfo(live: LiveApi): Snapshot["set"] {
  return {
    tempo: num(live.get("live_set", "tempo")),
    time_signature: {
      numerator: num(live.get("live_set", "signature_numerator")),
      denominator: num(live.get("live_set", "signature_denominator")) as 1 | 2 | 4 | 8 | 16,
    },
    loop: {
      enabled: flag(live.get("live_set", "loop")),
      start_beats: num(live.get("live_set", "loop_start")),
      length_beats: num(live.get("live_set", "loop_length")),
    },
  };
}

/** A song track's group's LOM id, or undefined when it isn't grouped. */
export function readGroupId(live: LiveApi, path: string): number | undefined {
  return flag(live.get(path, "is_grouped")) ? num(live.get(path, "group_track").slice(1)) : undefined;
}

function routingShape(diagnostics: Diagnostics, path: string, property: string, raw: string): void {
  diagnostics.report({
    code: "D6.routing_shape",
    decision: 6,
    severity: "warn",
    observed: raw.length > 200 ? raw.slice(0, 200) + "…" : raw,
    limit: '{"' + property + '": {"display_name": …}}',
    detail: path + " " + property,
  });
}

/** A routing property's display_name. Live 11 wraps it: {"<property>": {"display_name": …}}. */
function routingName(live: LiveApi, diagnostics: Diagnostics, path: string, property: string): string {
  const raw = text(live.get(path, property));
  let parsed: unknown;
  try {
    parsed = JSON.parse(raw);
  } catch {
    routingShape(diagnostics, path, property, raw);
    return "";
  }
  if (isObject(parsed)) {
    const inner = parsed[property];
    if (isObject(inner) && typeof inner.display_name === "string") return inner.display_name;
  }
  routingShape(diagnostics, path, property, raw);
  if (isObject(parsed) && typeof parsed.display_name === "string") return parsed.display_name;
  return "";
}

/** A track's output routing (not the master's: it has none in the Live API). */
export function readRouting(live: LiveApi, diagnostics: Diagnostics, path: string): Routing {
  return {
    type: routingName(live, diagnostics, path, "output_routing_type"),
    channel: routingName(live, diagnostics, path, "output_routing_channel"),
  };
}

/** A track's mute and solo (not the master's). */
export function readSwitches(live: LiveApi, path: string): { mute: boolean; solo: boolean } {
  return { mute: flag(live.get(path, "mute")), solo: flag(live.get(path, "solo")) };
}

/** A track's name. */
export function readName(live: LiveApi, path: string): string {
  return text(live.get(path, "name"));
}

function emptyParameter(): Parameter {
  return { name: "", value: 0, display: "", min: 0, max: 0, is_quantized: false };
}

function isObject(value: unknown): value is { [key: string]: unknown } {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

class Reader implements FullRead {
  private readonly steps: (() => void)[] = [];
  private next = 0;
  private readonly result: Snapshot = {
    schema_version: SNAPSHOT_SCHEMA_VERSION,
    set: {
      tempo: 120,
      time_signature: { numerator: 4, denominator: 4 },
      loop: { enabled: false, start_beats: 0, length_beats: 4 },
    },
    tracks: [],
  };
  /** Return tracks' refs by index, for sends. */
  private readonly returnRefs: TrackRef[] = [];
  /** song.tracks entries waiting for their group's ref, with the group's LOM id. */
  private readonly grouped: { track: Track; groupId: number }[] = [];
  /** For a one-track read: the set's other tracks, for group and send refs. */
  private readonly others: Track[] = [];

  constructor(
    private readonly live: LiveApi,
    private readonly diagnostics: Diagnostics,
    private readonly log: (line: string) => void,
    private readonly watcher: Watcher,
    one?: OneTrack,
  ) {
    if (one !== undefined) {
      this.others = one.others;
      for (const other of one.others) {
        if (other.kind === "return") this.returnRefs[other.track_ref.index] = other.track_ref;
      }
      this.queueTrack(one.path, one.list, one.index, one.position);
      this.steps.push(() => {
        this.resolveGroups();
      });
      return;
    }
    this.steps.push(() => {
      this.readSet();
    });
    this.steps.push(() => {
      this.listTracks();
    });
  }

  step(): boolean {
    const work = this.steps[this.next];
    if (work !== undefined) {
      this.next += 1;
      work();
    }
    return this.next >= this.steps.length;
  }

  snapshot(): Snapshot {
    if (this.next < this.steps.length) throw new Error("the full read isn't complete");
    return this.result;
  }

  private readSet(): void {
    this.result.set = readSetInfo(this.live);
    this.watcher.set();
  }

  private listTracks(): void {
    const tracks = this.live.getChildren("live_set", "tracks");
    const returns = this.live.getChildren("live_set", "return_tracks");
    this.watcher.trackLists();
    for (let i = 0; i < tracks.length; i++) this.queueTrack(tracks[i] ?? "", "song", i, i);
    for (let i = 0; i < returns.length; i++) this.queueTrack(returns[i] ?? "", "return", i, tracks.length + i);
    this.queueTrack("live_set master_track", "master", 0, tracks.length + returns.length);
    // Runs after every track's header, so each group's ref exists.
    this.steps.push(() => {
      this.resolveGroups();
    });
  }

  /** position is the track's place in the snapshot's tracks. */
  private queueTrack(path: string, list: TrackList, index: number, position: number): void {
    this.steps.push(() => {
      this.readTrackHeader(path, list, index, position);
    });
  }

  /** Identity, kind and group (Decision 6). Queues the rest of the track. */
  private readTrackHeader(path: string, list: TrackList, index: number, position: number): void {
    const live = this.live;
    const ref: TrackRef = { lom_id: live.id(path), index, name: readName(live, path) };
    let kind: Kind = list === "return" ? "return" : "master";
    if (list === "song") {
      if (flag(live.get(path, "is_foldable"))) kind = "group";
      else if (flag(live.get(path, "has_midi_input"))) kind = "midi";
      else kind = "audio";
    }
    const track: Track = {
      track_ref: ref,
      kind,
      output_routing: { type: "", channel: "" },
      mixer: { volume: emptyParameter(), pan: emptyParameter(), mute: false, solo: false },
      sends: [],
      devices: [],
    };
    this.result.tracks.push(track);
    if (list === "return") this.returnRefs[index] = ref;
    if (list === "song") {
      const groupId = readGroupId(live, path);
      if (groupId !== undefined) this.grouped.push({ track, groupId });
    }
    // The master has no routing, mute or solo in the Live API (phase-3-results.md, check 4).
    if (list !== "master") {
      track.output_routing = readRouting(live, this.diagnostics, path);
      const switches = readSwitches(live, path);
      track.mixer.mute = switches.mute;
      track.mixer.solo = switches.solo;
    }
    // In the same step as the reads, so no change slips between them and the observers.
    this.watcher.trackHeader(path, position, list);
    this.steps.push(() => {
      this.queueMixerAndDevices(path, list, track, position);
    });
  }

  private queueMixerAndDevices(path: string, list: TrackList, track: Track, position: number): void {
    const mixer = path + " mixer_device";
    this.steps.push(() => {
      track.mixer.volume = this.readParameter(mixer + " volume");
      this.watcher.parameter(mixer + " volume", { track: position, kind: "volume", index: 0, parameter: 0 });
    });
    this.steps.push(() => {
      track.mixer.pan = this.readParameter(mixer + " panning");
      this.watcher.parameter(mixer + " panning", { track: position, kind: "pan", index: 0, parameter: 0 });
    });
    // Returns can send to other returns in Live, but the schema lists sends only for tracks.
    if (list === "song") {
      const sends = this.live.getChildren(mixer, "sends");
      for (let i = 0; i < sends.length; i++) this.queueSend(sends[i] ?? "", i, track, position);
    }
    const devices = this.live.getChildren(path, "devices");
    for (let i = 0; i < devices.length; i++) this.queueDevice(devices[i] ?? "", i, track, position);
  }

  private queueSend(path: string, index: number, track: Track, position: number): void {
    this.steps.push(() => {
      // A send's index is its return's index (phase-3-results.md, check 4).
      const ref = this.returnRefs[index];
      if (ref !== undefined) {
        track.sends.push({ return_track: ref, level: this.readParameter(path) });
        this.watcher.parameter(path, { track: position, kind: "send", index: track.sends.length - 1, parameter: 0 });
      }
    });
  }

  private queueDevice(path: string, index: number, track: Track, position: number): void {
    this.steps.push(() => {
      track.devices.push(this.readDevice(path, index, position));
    });
  }

  private readDevice(path: string, index: number, position: number): Device {
    const live = this.live;
    this.watcher.device(path, position);
    const className = text(live.get(path, "class_name"));
    const type = deviceType(className);
    if (!type.known) {
      this.diagnostics.report({
        code: "D6.unknown_class",
        decision: 6,
        severity: "warn",
        observed: className,
        limit: "known built-in, plug-in and Max for Live classes",
        detail: path + ", reported as " + type.type,
      });
    }
    const device: Device = {
      class_name: className,
      name: text(live.get(path, "name")),
      device_type: type.type,
      chain_index: index,
      latency_samples: 0,
      parameters: [],
    };
    if (flag(live.get(path, "can_have_chains"))) {
      this.steps.push(() => {
        device.latency_samples = this.effectiveLatency(path, true, position);
      });
    } else {
      device.latency_samples = this.ownLatency(path);
    }
    const parameters = live.getChildren(path, "parameters");
    for (const parameter of parameters) {
      this.steps.push(() => {
        device.parameters.push(this.readParameter(parameter));
        const place = { track: position, kind: "device" as const, index, parameter: device.parameters.length - 1 };
        this.watcher.parameter(parameter, place);
      });
    }
    return device;
  }

  private ownLatency(path: string): number {
    return Math.max(0, Math.round(num(this.live.get(path, "latency_in_samples"))));
  }

  /**
   * Decision 5, updated after Phase 3: a rack's latency is the largest total across its chains,
   * recursing into nested racks. Live reports 0 on the rack itself; D5.rack_reports_latency
   * fires if that ever changes.
   */
  private effectiveLatency(path: string, isRack: boolean, position: number): number {
    if (!isRack) return this.ownLatency(path);
    this.watcher.rack(path, position);
    const own = this.ownLatency(path);
    if (own !== 0) {
      this.diagnostics.report({
        code: "D5.rack_reports_latency",
        decision: 5,
        severity: "warn",
        observed: own,
        limit: 0,
        detail: path,
      });
    }
    let longest = 0;
    for (const chain of this.live.getChildren(path, "chains")) {
      this.watcher.chain(chain, position);
      let total = 0;
      for (const device of this.live.getChildren(chain, "devices")) {
        this.logRackProbe(device);
        this.watcher.innerDevice(device, position);
        total += this.effectiveLatency(device, flag(this.live.get(device, "can_have_chains")), position);
      }
      if (total > longest) longest = total;
    }
    return longest;
  }

  /** Decision 3: a probe inside a rack isn't mapped. It's logged so the user can find it. */
  private logRackProbe(path: string): void {
    const className = text(this.live.get(path, "class_name"));
    if (className !== VST_CLASS && className !== AU_CLASS) return;
    for (const parameter of this.live.getChildren(path, "parameters")) {
      if (text(this.live.get(parameter, "name")) === PROBE_PARAMETER) {
        this.log("mixcompanion: a probe inside a rack isn't mapped: " + path);
        return;
      }
    }
  }

  private readParameter(path: string): Parameter {
    const live = this.live;
    const value = num(live.get(path, "value"));
    return {
      name: text(live.get(path, "name")),
      value,
      display: text(live.call(path, "str_for_value", value)),
      min: num(live.get(path, "min")),
      max: num(live.get(path, "max")),
      is_quantized: flag(live.get(path, "is_quantized")),
    };
  }

  private resolveGroups(): void {
    const byId: { [id: string]: TrackRef } = {};
    for (const track of this.others.concat(this.result.tracks)) {
      if (track.kind !== "return" && track.kind !== "master") byId[String(track.track_ref.lom_id)] = track.track_ref;
    }
    for (const entry of this.grouped) {
      const group = byId[String(entry.groupId)];
      if (group !== undefined) {
        entry.track.group_parent = { lom_id: group.lom_id, index: group.index, name: group.name };
      }
    }
  }
}

/** One track to read again: where it is in Live and in the snapshot, and the snapshot's other tracks. */
export interface OneTrack {
  path: string;
  list: TrackList;
  /** Its index in its Live list. */
  index: number;
  /** Its place in the snapshot's tracks. */
  position: number;
  others: Track[];
}

/** Reads one track again. The snapshot it gives holds only that track. */
export function startTrackRead(
  live: LiveApi,
  diagnostics: Diagnostics,
  log: (line: string) => void,
  watcher: Watcher,
  one: OneTrack,
): FullRead {
  return new Reader(live, diagnostics, log, watcher, one);
}

/**
 * log gets a line for each probe found inside a rack, which the probe map leaves out (Decision
 * 3). watcher registers observers in the step that reads each object (phase-5.md).
 */
export function startFullRead(
  live: LiveApi,
  diagnostics: Diagnostics,
  log: (line: string) => void = () => undefined,
  watcher: Watcher = NO_WATCHER,
): FullRead {
  return new Reader(live, diagnostics, log, watcher);
}

/** Reads the whole snapshot in one pass. */
export function readSnapshot(live: LiveApi, diagnostics: Diagnostics, log?: (line: string) => void): Snapshot {
  const read = startFullRead(live, diagnostics, log);
  while (!read.step()) {
    // Each step does one unit of work.
  }
  return read.snapshot();
}

/** Reads the snapshot in slices of budgetMs, then calls done. No work happens before the first slice. */
export function readSliced(
  live: LiveApi,
  scheduler: Scheduler,
  diagnostics: Diagnostics,
  budgetMs: number,
  done: (snapshot: Snapshot) => void,
  log?: (line: string) => void,
  watcher?: Watcher,
): void {
  const read = startFullRead(live, diagnostics, log, watcher);
  let started: number | undefined;
  const slice = (): void => {
    const sliceStart = scheduler.now();
    if (started === undefined) started = sliceStart;
    for (;;) {
      if (read.step()) {
        const elapsed = scheduler.now() - started;
        if (elapsed > FULL_READ_SLOW_MS) {
          diagnostics.report({
            code: "D7.full_read_slow",
            decision: 7,
            severity: "warn",
            observed: Math.round(elapsed),
            limit: FULL_READ_SLOW_MS,
          });
        }
        done(read.snapshot());
        return;
      }
      if (scheduler.now() - sliceStart >= budgetMs) {
        scheduler.later(slice);
        return;
      }
    }
  };
  scheduler.later(slice);
}
