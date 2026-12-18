// A fake Live API over a JSON tree (F7 plan Phase 4). Trees live in companion/fixtures/lom/.
//
// Tree format: the root holds "live_set" and "live_app". In a node, an object is a child
// ("mixer_device"), a list of objects is a child list ("tracks"), and anything else is a property
// value (a scalar, or a list of scalars such as group_track's ["id", 185]). Keys starting with "$"
// are the fake's own: "$display" maps String(value) to str_for_value's answer, and "$versions" on
// live_app holds [major, minor, bugfix]. "id" is the node's LOM id.
//
// A property a node doesn't have reads as [0], as Live 11 answers for the master's routing,
// mute and solo. Such reads are recorded in `misses`.
//
// Observers bind to the node found at registration, as a Max LiveAPI follows its object, and
// fire once at once with registering set, as Max does. change() sets a property and fires its
// observers; fire() fires them without a change, for list properties edited in place.

import { readFileSync } from "node:fs";
import { join } from "node:path";

import type { LiveApi, LiveValue, Observer, Scheduler } from "../../src/lom/live";

// Compiled into build/test/test/fakes/, so the companion folder is four levels up.
export const LOM_FIXTURES = join(__dirname, "..", "..", "..", "..", "fixtures", "lom");

export type FakeNode = { [key: string]: unknown };

export interface Recorded {
  op: "get" | "set" | "call" | "id" | "getChildren" | "observe" | "release" | "observerCall";
  path: string;
  name: string;
  args: LiveValue[];
}

export class FakeClock {
  time = 0;
}

function isNode(value: unknown): value is FakeNode {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

export function loadTree(name: string): FakeNode {
  return JSON.parse(readFileSync(join(LOM_FIXTURES, `${name}.json`), "utf8")) as FakeNode;
}

export function loadExpected(name: string): unknown {
  return JSON.parse(readFileSync(join(LOM_FIXTURES, `${name}.expected.json`), "utf8"));
}

type Callback = (values: LiveValue[], registering: boolean) => void;

export interface FakeObserver {
  node: FakeNode;
  /** The path the observer was registered with. */
  path: string;
  property: string;
  callback: Callback;
  released: boolean;
}

export class FakeLive implements LiveApi {
  readonly recorded: Recorded[] = [];
  /** Every observer ever registered, released or not. */
  readonly observers: FakeObserver[] = [];
  readonly misses: string[] = [];
  /** Fake milliseconds each operation takes. */
  costMs = 0;

  constructor(
    readonly tree: FakeNode,
    readonly clock: FakeClock = new FakeClock(),
  ) {}

  static load(name: string, clock?: FakeClock): FakeLive {
    return new FakeLive(loadTree(name), clock);
  }

  /** The node at a LOM path, such as "live_set tracks 0 devices 1". */
  node(path: string): FakeNode {
    const tokens = path.split(" ");
    let current: unknown = this.tree[tokens[0] ?? ""];
    for (let i = 1; i < tokens.length; i++) {
      if (!isNode(current)) break;
      const next: unknown = current[tokens[i] ?? ""];
      if (Array.isArray(next)) {
        i += 1;
        current = next[Number(tokens[i])];
      } else {
        current = next;
      }
    }
    if (!isNode(current)) throw new Error(`fake: no object at "${path}"`);
    return current;
  }

  private record(op: Recorded["op"], path: string, name: string, args: LiveValue[] = []): void {
    this.recorded.push({ op, path, name, args });
    this.clock.time += this.costMs;
  }

  get(path: string, property: string): LiveValue[] {
    this.record("get", path, property);
    return this.valuesOf(this.node(path), path, property);
  }

  private valuesOf(node: FakeNode, path: string, property: string): LiveValue[] {
    const value = node[property];
    if (value === undefined) {
      this.misses.push(`${path} ${property}`);
      return [0];
    }
    if (isNode(value) || (Array.isArray(value) && value.some(isNode))) {
      throw new Error(`fake: ${path} ${property} is an object, not a property`);
    }
    return Array.isArray(value) ? (value as LiveValue[]) : [value as LiveValue];
  }

  set(path: string, property: string, value: LiveValue): void {
    this.record("set", path, property, [value]);
    this.node(path)[property] = value;
  }

  call(path: string, fn: string, ...args: LiveValue[]): LiveValue[] {
    this.record("call", path, fn, args);
    return this.callOn(this.node(path), path, fn, args);
  }

  private callOn(node: FakeNode, path: string, fn: string, args: LiveValue[]): LiveValue[] {
    if (fn === "str_for_value") {
      const display = node.$display as Record<string, string> | undefined;
      const text = display?.[String(args[0])];
      if (text === undefined) throw new Error(`fake: no display for ${String(args[0])} at "${path}"`);
      return [text];
    }
    const versions = node.$versions as number[] | undefined;
    const index = ["get_major_version", "get_minor_version", "get_bugfix_version"].indexOf(fn);
    if (versions && index >= 0) return [versions[index] ?? 0];
    return [];
  }

  id(path: string): number {
    this.record("id", path, "id");
    return this.node(path).id as number;
  }

  getChildren(path: string, property: string): string[] {
    this.record("getChildren", path, property);
    const list = this.node(path)[property];
    if (!Array.isArray(list)) throw new Error(`fake: ${path} ${property} is not a list`);
    return list.map((_, i) => `${path} ${property} ${String(i)}`);
  }

  observe(path: string, property: string, callback: Callback): Observer {
    this.record("observe", path, property);
    const node = this.node(path);
    const entry: FakeObserver = { node, path, property, callback, released: false };
    this.observers.push(entry);
    callback(this.observedValues(node, path, property), true);
    return {
      call: (fn, ...args) => {
        this.record("observerCall", path, fn, args);
        if (entry.released) throw new Error(`fake: call on a released observer of ${path} ${property}`);
        return this.callOn(node, path, fn, args);
      },
      release: () => {
        this.record("release", path, property);
        entry.released = true;
      },
    };
  }

  /** A list property's callback carries its children's ids, as Live's does. */
  private observedValues(node: FakeNode, path: string, property: string): LiveValue[] {
    const value = node[property];
    if (Array.isArray(value) && value.some(isNode)) {
      const ids: LiveValue[] = [];
      for (const child of value as FakeNode[]) ids.push("id", child.id as number);
      return ids;
    }
    return this.valuesOf(node, path, property);
  }

  /** Observers still registered. */
  active(): FakeObserver[] {
    return this.observers.filter((o) => !o.released);
  }

  /**
   * Sets a property as Live would and fires its observers. display, if given, becomes
   * str_for_value's answer for the new value.
   */
  change(path: string, property: string, value: unknown, display?: string): void {
    const node = this.node(path);
    node[property] = value;
    if (display !== undefined) {
      const map = (node.$display ?? {}) as Record<string, string>;
      map[String(value)] = display;
      node.$display = map;
    }
    this.fire(path, property);
  }

  /** Fires the observers of a property on the node at path, as Live does after a change. */
  fire(path: string, property: string): void {
    const node = this.node(path);
    for (const o of this.observers.slice()) {
      if (!o.released && o.node === node && o.property === property) {
        o.callback(this.observedValues(node, path, property), false);
      }
    }
  }
}

interface Scheduled {
  due: number;
  seq: number;
  fn: () => void;
}

/**
 * Runs later() callbacks in order of their due time, then the order they were scheduled, and
 * records how long each one took on the fake clock. Running a callback moves the clock to its
 * due time if that's later.
 */
export class FakeScheduler implements Scheduler {
  private queue: Scheduled[] = [];
  private seq = 0;
  readonly sliceMs: number[] = [];

  constructor(readonly clock: FakeClock) {}

  now(): number {
    return this.clock.time;
  }

  later(fn: () => void, delayMs = 0): void {
    this.queue.push({ due: this.clock.time + delayMs, seq: this.seq++, fn });
  }

  /** Callbacks waiting to run. */
  get pending(): number {
    return this.queue.length;
  }

  private takeNext(until: number): Scheduled | undefined {
    let best = -1;
    for (let i = 0; i < this.queue.length; i++) {
      const item = this.queue[i];
      const current = this.queue[best];
      if (item === undefined || item.due > until) continue;
      if (current === undefined || item.due < current.due || (item.due === current.due && item.seq < current.seq)) best = i;
    }
    return best < 0 ? undefined : this.queue.splice(best, 1)[0];
  }

  /** Runs callbacks due by `until`, and any they queue that are due by then. Leaves the clock at least at `until`. */
  runUntil(until: number, limit = 1_000_000): void {
    for (let n = 0; ; n++) {
      if (n >= limit) throw new Error("fake scheduler: too many slices");
      const next = this.takeNext(until);
      if (next === undefined) break;
      if (next.due > this.clock.time) this.clock.time = next.due;
      const start = this.clock.time;
      next.fn();
      this.sliceMs.push(this.clock.time - start);
    }
    if (this.clock.time < until) this.clock.time = until;
  }

  /** Runs queued callbacks, and any they queue, until none are left. */
  drain(limit = 1_000_000): void {
    for (let n = 0; this.queue.length > 0; n++) {
      if (n >= limit) throw new Error("fake scheduler: too many slices");
      const next = this.takeNext(Infinity);
      if (next === undefined) break;
      if (next.due > this.clock.time) this.clock.time = next.due;
      const start = this.clock.time;
      next.fn();
      this.sliceMs.push(this.clock.time - start);
    }
  }
}
