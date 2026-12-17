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

import { readFileSync } from "node:fs";
import { join } from "node:path";

import type { LiveApi, LiveValue, Scheduler } from "../../src/lom/live";

// Compiled into build/test/test/fakes/, so the companion folder is four levels up.
export const LOM_FIXTURES = join(__dirname, "..", "..", "..", "..", "fixtures", "lom");

export type FakeNode = { [key: string]: unknown };

export interface Recorded {
  op: "get" | "set" | "call" | "id" | "getChildren";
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

export class FakeLive implements LiveApi {
  readonly recorded: Recorded[] = [];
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
    const value = this.node(path)[property];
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
    const node = this.node(path);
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
}

/** Runs later() callbacks when drained, and records how long each one took on the fake clock. */
export class FakeScheduler implements Scheduler {
  private queue: (() => void)[] = [];
  readonly sliceMs: number[] = [];

  constructor(readonly clock: FakeClock) {}

  now(): number {
    return this.clock.time;
  }

  later(fn: () => void): void {
    this.queue.push(fn);
  }

  /** Runs queued callbacks, and any they queue, until none are left. */
  drain(limit = 1_000_000): void {
    for (let n = 0; this.queue.length > 0; n++) {
      if (n >= limit) throw new Error("fake scheduler: too many slices");
      const fn = this.queue.shift();
      const start = this.clock.time;
      fn?.();
      this.sliceMs.push(this.clock.time - start);
    }
  }
}
