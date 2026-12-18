// The Live API as src/lom uses it (F7 plan Phase 4). Everything in src/lom reaches Live through
// this interface, wrapped by readOnly() (readonly.ts). max-live.ts implements it over Max's
// LiveAPI, and test/fakes/fake-live.ts over a fake tree.

/** A value the Live API returns. Booleans arrive as 0 or 1. */
export type LiveValue = number | string;

/**
 * One property observed on one object. The observer follows its object, not its path, as a Max
 * LiveAPI does once made.
 */
export interface Observer {
  /** Calls a function on the observed object, such as str_for_value, with no re-pointing. */
  call(fn: string, ...args: LiveValue[]): LiveValue[];
  /** Stops observing. */
  release(): void;
}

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
  /**
   * Calls callback with the property's values each time it changes. Max also calls it while
   * registering (id, then the value); those calls are passed on with registering set.
   */
  observe(path: string, property: string, callback: (values: LiveValue[], registering: boolean) => void): Observer;
}

/** Runs work later on Max's thread (a Task in Max), and tells the time in milliseconds. */
export interface Scheduler {
  now(): number;
  /** Runs fn after delayMs (0 if left out). */
  later(fn: () => void, delayMs?: number): void;
}
