/** Globals that Max's [js] object provides. Only what src/lom uses is declared. */

/** Prints to the Max console. */
declare function post(...args: unknown[]): void;

/** Sends a message out of one of the [js] object's outlets. */
declare function outlet(index: number, ...args: unknown[]): void;

/** Max's own details. `version` is the digits of the version, such as 858 for 8.5.8. */
declare const max: { version: number | string };

/** Runs a function on Max's scheduler. */
declare class Task {
  constructor(fn: () => void, owner?: unknown);
  /** Runs the function once, after delay milliseconds. */
  schedule(delay?: number): void;
  cancel(): void;
}

/**
 * One Live Object Model object, re-pointed by setting `path`. Setting `property` observes it,
 * calling the callback with [property, ...values]; setting it to "" stops.
 */
declare class LiveAPI {
  constructor(callback?: (args: unknown) => void, path?: string);
  path: string;
  property: string;
  readonly id: number | string;
  get(property: string): unknown;
  set(property: string, value: unknown): void;
  call(fn: string, ...args: unknown[]): unknown;
  getcount(property: string): number;
}
