// Observers (F7 goals.md Decision 7, plan Phase 5, phase-5.md). The reader calls a Watcher in
// the step that reads each object, so the observer is registered before Live can change it.
// Callbacks only mark what changed; the device's flush re-reads it. Observers are kept by scope,
// the set's or one track's, so a track's can be dropped and registered again after a structural
// change. Plain objects only: [js] is ES5 (ADR-007).
import type { Diagnostics } from "./diagnostics";
import type { LiveApi, LiveValue, Observer } from "./live";

export type TrackList = "song" | "return" | "master";

/** Where a parameter sits in the snapshot. index is the send or device; parameter the device's parameter. */
export interface ParameterPlace {
  track: number;
  kind: "volume" | "pan" | "send" | "device";
  index: number;
  parameter: number;
}

/** What the reader tells the observing side, in the step that read it. */
export interface Watcher {
  set(): void;
  /** The set's track and return lists. */
  trackLists(): void;
  /** A track's header and its device list. */
  trackHeader(path: string, position: number, list: TrackList): void;
  parameter(path: string, place: ParameterPlace): void;
  /** A track's device: its name, latency and parameter list. */
  device(path: string, position: number): void;
  /** A rack's chain list. */
  rack(path: string, position: number): void;
  /** A rack chain's device list. */
  chain(path: string, position: number): void;
  /** A device inside a rack chain: its latency. */
  innerDevice(path: string, position: number): void;
}

/** For reads that observe nothing. */
export const NO_WATCHER: Watcher = {
  set: () => undefined,
  trackLists: () => undefined,
  trackHeader: () => undefined,
  parameter: () => undefined,
  device: () => undefined,
  rack: () => undefined,
  chain: () => undefined,
  innerDevice: () => undefined,
};

/** The song's properties in the snapshot's set. */
export const SET_PROPERTIES = ["tempo", "signature_numerator", "signature_denominator", "loop", "loop_start", "loop_length"];
/** A track's properties in its snapshot header, by the list it's in. The master has only a name. */
const HEADER_PROPERTIES: { [list: string]: string[] } = {
  song: ["name", "mute", "solo", "output_routing_type", "output_routing_channel", "group_track"],
  return: ["name", "mute", "solo", "output_routing_type", "output_routing_channel"],
  master: ["name"],
};

/** D7.callback_rate fires when this many seconds in a row each have more callbacks than the limit. */
export const CALLBACK_RATE_LIMIT = 1000;
export const CALLBACK_RATE_SECONDS = 10;

export interface ValueChange {
  place: ParameterPlace;
  value: number;
  /** The parameter's own observer, for str_for_value (Decision 7, refinement 2). */
  observer: Observer;
}

export interface HeaderChange {
  path: string;
  position: number;
  list: TrackList;
}

export interface Dirty {
  set: boolean;
  /** The track or return list changed: everything is read again. */
  lists: boolean;
  /** Positions of tracks whose devices changed, to be read again. */
  structure: number[];
  headers: HeaderChange[];
  values: ValueChange[];
}

/** The set's scope; a track's is its position. */
const SET_SCOPE = "set";

interface Entry {
  observer: Observer;
  /** From now on its callbacks are ignored, until it's released and Live stops sending them. */
  drop: () => void;
}

function placeKey(place: ParameterPlace): string {
  return [place.track, place.kind, place.index, place.parameter].join(":");
}

export class Observation implements Watcher {
  private scopes: { [scope: string]: Entry[] } = {};
  private dirtySet = false;
  private dirtyLists = false;
  private structure: { [position: string]: boolean } = {};
  private structureOrder: number[] = [];
  private headers: { [position: string]: HeaderChange } = {};
  private headerOrder: string[] = [];
  private values: { [key: string]: ValueChange } = {};
  private valueOrder: string[] = [];
  /** D7.callback_rate: the current one-second window, its count, and the run of busy windows. */
  private window = -1;
  private windowCount = 0;
  private busyRun = 0;

  constructor(
    private readonly live: LiveApi,
    private readonly now: () => number,
    private readonly diagnostics: Diagnostics,
    /** Called after each change, so the device can schedule a flush. */
    private readonly onDirty: () => void,
  ) {}

  set(): void {
    for (const property of SET_PROPERTIES) {
      this.watch(SET_SCOPE, "live_set", property, () => {
        this.dirtySet = true;
      });
    }
  }

  trackLists(): void {
    for (const property of ["tracks", "return_tracks"]) {
      this.watch(SET_SCOPE, "live_set", property, () => {
        this.dirtyLists = true;
      });
    }
  }

  trackHeader(path: string, position: number, list: TrackList): void {
    const key = String(position);
    for (const property of HEADER_PROPERTIES[list] ?? []) {
      this.watch(key, path, property, () => {
        if (this.headers[key] === undefined) this.headerOrder.push(key);
        this.headers[key] = { path, position, list };
      });
    }
    this.watchStructure(path, ["devices"], position);
  }

  device(path: string, position: number): void {
    this.watchStructure(path, ["name", "latency_in_samples", "parameters"], position);
  }

  rack(path: string, position: number): void {
    this.watchStructure(path, ["chains"], position);
  }

  chain(path: string, position: number): void {
    this.watchStructure(path, ["devices"], position);
  }

  innerDevice(path: string, position: number): void {
    this.watchStructure(path, ["latency_in_samples"], position);
  }

  parameter(path: string, place: ParameterPlace): void {
    const key = placeKey(place);
    const own: { observer?: Observer } = {};
    own.observer = this.watch(String(place.track), path, "value", (values) => {
      if (own.observer === undefined) return;
      if (this.values[key] === undefined) this.valueOrder.push(key);
      this.values[key] = { place, value: Number(values[0]), observer: own.observer };
    });
  }

  hasDirty(): boolean {
    return (
      this.dirtySet ||
      this.dirtyLists ||
      this.structureOrder.length > 0 ||
      this.headerOrder.length > 0 ||
      this.valueOrder.length > 0
    );
  }

  /** What changed since the last take, in the order it first changed. */
  take(): Dirty {
    const dirty: Dirty = {
      set: this.dirtySet,
      lists: this.dirtyLists,
      structure: this.structureOrder,
      headers: [],
      values: [],
    };
    for (const key of this.headerOrder) {
      const header = this.headers[key];
      if (header !== undefined) dirty.headers.push(header);
    }
    for (const key of this.valueOrder) {
      const value = this.values[key];
      if (value !== undefined) dirty.values.push(value);
    }
    this.dirtySet = false;
    this.dirtyLists = false;
    this.structure = {};
    this.structureOrder = [];
    this.headers = {};
    this.headerOrder = [];
    this.values = {};
    this.valueOrder = [];
    return dirty;
  }

  /** Observers registered and not dropped. */
  get count(): number {
    let n = 0;
    for (const scope in this.scopes) n += this.scopes[scope]?.length ?? 0;
    return n;
  }

  /**
   * Drops a track's observers, or every observer when position is left out, and returns them
   * for the caller to release in slices. Their callbacks are ignored from now on.
   */
  drop(position?: number): Observer[] {
    const out: Observer[] = [];
    const kept: { [scope: string]: Entry[] } = {};
    for (const scope in this.scopes) {
      const entries = this.scopes[scope] ?? [];
      if (position !== undefined && scope !== String(position)) {
        kept[scope] = entries;
        continue;
      }
      for (const entry of entries) {
        entry.drop();
        out.push(entry.observer);
      }
    }
    this.scopes = kept;
    return out;
  }

  private watchStructure(path: string, properties: string[], position: number): void {
    const key = String(position);
    for (const property of properties) {
      this.watch(key, path, property, () => {
        if (this.structure[key] === true) return;
        this.structure[key] = true;
        this.structureOrder.push(position);
      });
    }
  }

  private watch(scope: string, path: string, property: string, onChange: (values: LiveValue[]) => void): Observer {
    const state = { dropped: false };
    const observer = this.live.observe(path, property, (values, registering) => {
      // Registration's own callbacks are the read this step just did.
      if (registering || state.dropped) return;
      this.countCallback();
      onChange(values);
      this.onDirty();
    });
    const list = this.scopes[scope] ?? [];
    list.push({
      observer,
      drop: () => {
        state.dropped = true;
      },
    });
    this.scopes[scope] = list;
    return observer;
  }

  private countCallback(): void {
    const window = Math.floor(this.now() / 1000);
    if (window !== this.window) {
      if (this.windowCount > CALLBACK_RATE_LIMIT) {
        this.busyRun += 1;
        if (this.busyRun >= CALLBACK_RATE_SECONDS) {
          this.diagnostics.report({
            code: "D7.callback_rate",
            decision: 7,
            severity: "warn",
            observed: this.windowCount,
            limit: CALLBACK_RATE_LIMIT,
            detail: String(this.busyRun) + " seconds in a row",
          });
        }
      } else {
        this.busyRun = 0;
      }
      // A quiet second between two busy ones breaks the run.
      if (window !== this.window + 1) this.busyRun = 0;
      this.window = window;
      this.windowCount = 0;
    }
    this.windowCount += 1;
  }
}
