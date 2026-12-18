// The [js] bundle runs end to end with stand-ins for Max's globals (F7 plan Phases 4 and 5):
// bang() reads a fake tree through LiveAPI and Task, sends the snapshot and the probe map out of
// outlet 0, and a change in the tree sends a patch. The
// context has no ES2015 built-ins, as in Max 8's [js]. Needs `npm run build` first, as CI runs
// it before `npm test`.
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { createContext, runInContext } from "node:vm";

import { FakeLive, loadExpected } from "../fakes/fake-live";

// Compiled into build/test/test/lom/, so the companion root is four levels up.
const BUNDLE = join(__dirname, "..", "..", "..", "..", "dist", "lom", "companion.js");

// Removed from the context before the bundle loads: [js] in Max 8 is ES5 (ADR-007).
const NOT_ES5 = `
  delete globalThis.Map; delete globalThis.Set; delete globalThis.WeakMap; delete globalThis.WeakSet;
  delete globalThis.Symbol; delete globalThis.Promise; delete globalThis.Proxy; delete globalThis.Reflect;
  delete Object.assign; delete Object.entries; delete Object.values; delete Array.from; delete Array.of;
  delete Array.prototype.includes; delete Array.prototype.find; delete Array.prototype.findIndex;
  delete Array.prototype.fill; delete String.prototype.includes; delete String.prototype.startsWith;
  delete String.prototype.endsWith; delete String.prototype.repeat; delete String.prototype.padStart;
  delete Number.isInteger; delete Number.isNaN;
`;

interface MaxRun {
  outlets: unknown[][];
  posts: string[];
  liveApis: number;
  /** LiveAPI objects observing a property. */
  observing: number;
  context: { bang: () => void; outlets: unknown };
  drain: () => void;
}

/** Loads the bundle with Max's globals over a fake tree. */
function loadBundle(fake: FakeLive): MaxRun {
  const outlets: unknown[][] = [];
  const posts: string[] = [];
  let liveApis = 0;
  let observing = 0;
  const tasks: (() => void)[] = [];

  // Max's LiveAPI: one object re-pointed by path for reads, and one per observer. Single values
  // come back bare, as Max returns str_for_value's string, so the bundle's list handling is
  // exercised. Setting property calls back at once with ["id", n] and then [property, ...values],
  // as Max does (phase-3-results.md, check 2), and "" releases.
  class LiveAPI {
    path: string;
    private readonly callback: ((args: unknown[]) => void) | undefined;
    private observer: { release: () => void } | undefined;
    private observed = "";
    constructor(callback: ((args: unknown[]) => void) | undefined, path: string) {
      liveApis += 1;
      this.callback = callback;
      this.path = path;
    }
    get property(): string {
      return this.observed;
    }
    set property(name: string) {
      if (this.observer) {
        this.observer.release();
        this.observer = undefined;
        observing -= 1;
      }
      this.observed = name;
      if (name === "") return;
      const callback = this.callback;
      if (!callback) throw new Error("LiveAPI: observing without a callback");
      observing += 1;
      callback.call(this, ["id", fake.id(this.path)]);
      this.observer = fake.observe(this.path, name, (values) => {
        callback.call(this, [name, ...values]);
      });
    }
    get id(): number {
      return fake.id(this.path);
    }
    get(property: string): unknown {
      return fake.get(this.path, property);
    }
    set(property: string, value: number | string): void {
      fake.set(this.path, property, value);
    }
    call(fn: string, ...args: (number | string)[]): unknown {
      const result = fake.call(this.path, fn, ...args);
      return result.length === 1 ? result[0] : result;
    }
    getcount(property: string): number {
      return fake.getChildren(this.path, property).length;
    }
  }

  class Task {
    constructor(private readonly fn: () => void) {}
    // Delays are ignored: tasks run in the order they were scheduled.
    schedule(): void {
      tasks.push(this.fn);
    }
    cancel(): void {
      // Not used by the bundle.
    }
  }

  const context = createContext({
    LiveAPI,
    Task,
    max: { version: 858 },
    post: (...args: unknown[]) => posts.push(args.join(" ")),
    outlet: (...args: unknown[]) => outlets.push(args),
  }) as MaxRun["context"];
  runInContext(NOT_ES5, context);
  runInContext(readFileSync(BUNDLE, "utf8"), context, { filename: "companion.js" });
  return {
    outlets,
    posts,
    get liveApis() {
      return liveApis;
    },
    get observing() {
      return observing;
    },
    context,
    drain: () => {
      for (let n = 0; tasks.length > 0; n++) {
        if (n > 100_000) throw new Error("too many tasks");
        tasks.shift()?.();
      }
    },
  };
}

test("the lom bundle exists after the build", () => {
  assert.ok(existsSync(BUNDLE), `${BUNDLE} is missing; run npm run build`);
});

test("loading the bundle sets one outlet and touches no Live API", () => {
  const max = loadBundle(FakeLive.load("small-mixed"));
  assert.equal(max.context.outlets, 1);
  assert.equal(typeof max.context.bang, "function");
  assert.equal(max.liveApis, 0);
  assert.match(max.posts.join(""), /^mixcompanion lom \d+\.\d+\.\d+\n$/);
});

for (const name of ["small-mixed", "probes"]) {
  test(`${name}: bang reads the set in Tasks and sends its snapshot and probe map out of outlet 0`, () => {
    const fake = FakeLive.load(name);
    const max = loadBundle(fake);
    max.context.bang();
    assert.equal(max.outlets.length, 0, "nothing is sent before the first Task");
    max.drain();
    assert.ok(max.observing > 0, "observers are registered");
    assert.equal(max.liveApis, 1 + max.observing, "one shared LiveAPI for reads, one per observer");
    assert.equal(fake.active().length, max.observing);
    assert.equal(max.outlets.length, 2);
    const [index, json] = max.outlets[0] ?? [undefined, undefined];
    assert.equal(index, 0);
    assert.deepEqual(JSON.parse(String(json)), {
      schema_version: "0.2.0",
      type: "snapshot",
      revision: 0,
      snapshot: loadExpected(name),
    });
    const [mapIndex, mapJson] = max.outlets[1] ?? [undefined, undefined];
    assert.equal(mapIndex, 0);
    assert.equal((JSON.parse(String(mapJson)) as { type: string }).type, "probe_map");
    assert.deepEqual(
      fake.recorded.filter((r) => r.op === "set"),
      [],
    );
  });
}

test("a change in the set sends a patch out of outlet 0", () => {
  const fake = FakeLive.load("small-mixed");
  const max = loadBundle(fake);
  max.context.bang();
  max.drain();
  const before = max.outlets.length;
  fake.change("live_set tracks 1 devices 0 parameters 2", "value", 0.75, "+6.00 dB");
  max.drain();
  assert.equal(max.outlets.length, before + 1);
  const [index, json] = max.outlets[before] ?? [undefined, undefined];
  assert.equal(index, 0);
  assert.deepEqual(JSON.parse(String(json)), {
    schema_version: "0.2.0",
    type: "snapshot_patch",
    base_revision: 0,
    revision: 1,
    operations: [
      { op: "replace", path: "/tracks/1/devices/0/parameters/2/value", value: 0.75 },
      { op: "replace", path: "/tracks/1/devices/0/parameters/2/display", value: "+6.00 dB" },
    ],
  });
});
