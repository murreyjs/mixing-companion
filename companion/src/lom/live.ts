// The Live API as src/lom uses it (F7 plan Phase 4). Everything in src/lom reaches Live through
// this interface, wrapped by readOnly() (readonly.ts). max-live.ts implements it over Max's
// LiveAPI, and test/fakes/fake-live.ts over a fake tree. Observers arrive in Phase 5.

/** A value the Live API returns. Booleans arrive as 0 or 1. */
export type LiveValue = number | string;

/** Paths are LOM paths, such as "live_set tracks 0 mixer_device volume". */
export interface LiveApi {
  /** A property's values. A single value comes back as a one-item list. */
  get(path: string, property: string): LiveValue[];
  set(path: string, property: string, value: LiveValue): void;
  /** Calls a function on the object; its result as a list. */
  call(path: string, fn: string, ...args: LiveValue[]): LiveValue[];
  /** The object's LOM id in this session. */
  id(path: string): number;
  /** Paths of a list property's children, such as "live_set tracks 0", "live_set tracks 1". */
  getChildren(path: string, property: string): string[];
}

/** Runs work later on Max's thread (a Task in Max), and tells the time in milliseconds. */
export interface Scheduler {
  now(): number;
  later(fn: () => void): void;
}
