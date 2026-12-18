// The [js] bundle runs end to end with stand-ins for Max's globals (F7 plan Phase 4): bang()
// reads a fake tree through LiveAPI and Task, and sends one snapshot out of outlet 0. The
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
  context: { bang: () => void; outlets: unknown };
  drain: () => void;
}

/** Loads the bundle with Max's globals over a fake tree. */
function loadBundle(fake: FakeLive): MaxRun {
  const outlets: unknown[][] = [];
  const posts: string[] = [];
  let liveApis = 0;
  const tasks: (() => void)[] = [];

  // Max's LiveAPI: one object re-pointed by path. Single values come back bare, as Max returns
  // str_for_value's string, so the bundle's list handling is exercised.
  class LiveAPI {
    path: string;
    constructor(_callback: unknown, path: string) {
      liveApis += 1;
      this.path = path;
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
  test(`${name}: bang reads the set in Tasks and sends its snapshot out of outlet 0`, () => {
    const fake = FakeLive.load(name);
    const max = loadBundle(fake);
    max.context.bang();
    assert.equal(max.outlets.length, 0, "nothing is sent before the first Task");
    max.drain();
    assert.equal(max.liveApis, 1, "one shared LiveAPI object");
    assert.equal(max.outlets.length, 1);
    const [index, json] = max.outlets[0] ?? [undefined, undefined];
    assert.equal(index, 0);
    assert.deepEqual(JSON.parse(String(json)), {
      schema_version: "0.2.0",
      type: "snapshot",
      revision: 0,
      snapshot: loadExpected(name),
    });
    assert.deepEqual(
      fake.recorded.filter((r) => r.op === "set"),
      [],
    );
  });
}
