// The link bundle (F7 plan Phase 1, goals.md Decision 9): one CommonJS file that Node for Max
// loads with no node_modules beside it, and that exits cleanly when started outside Max.
// Needs `npm run build` first, as CI runs it before `npm test`.

import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { builtinModules } from "node:module";
import { join } from "node:path";
import { test } from "node:test";

// Compiled into build/test/test/link/, so the companion root is four levels up.
const COMPANION = join(__dirname, "..", "..", "..", "..");
const BUNDLE = join(COMPANION, "dist", "link", "link.js");

// Max provides max-api to [node.script]. ws requires its optional native add-ons in try/catch
// and falls back to JavaScript when they're missing, so those stay runtime requires
// (rollup.config.mjs). Everything else must be a Node built-in.
const ALLOWED_EXTERNALS = new Set(["max-api", "bufferutil", "utf-8-validate", ...builtinModules]);

// A require call, not one inside a string: ajv keeps `require("ajv/dist/runtime/...")` in strings
// for the standalone code it can emit, which it never runs.
const REQUIRE_CALL = /(?<![\w.$`'"])require\(\s*["']([^"']+)["']\s*\)/g;

function requiredModules(source: string): string[] {
  const names = [...source.matchAll(REQUIRE_CALL)].map((m) => m[1] ?? "");
  return names.map((name) => name.replace(/^node:/, ""));
}

function runBundle(node: string) {
  return spawnSync(node, [BUNDLE], { cwd: COMPANION, encoding: "utf8", timeout: 10_000 });
}

test("the link bundle exists after the build", () => {
  assert.ok(existsSync(BUNDLE), `${BUNDLE} is missing; run npm run build`);
});

test("the link bundle requires only Node built-ins and max-api", () => {
  const outside = requiredModules(readFileSync(BUNDLE, "utf8")).filter(
    (name) => !ALLOWED_EXTERNALS.has(name),
  );
  assert.deepEqual(outside, []);
});

test("outside Max the link says max-api is missing and exits 0", () => {
  const result = runBundle(process.execPath);
  assert.equal(result.status, 0, result.stderr);
  assert.match(result.stdout + result.stderr, /max-api/);
});

// Node for Max in Live 11 is Node 16.6 (ADR-007). Set MIXCOMPANION_NODE16 to a Node 16 binary
// to run the bundle on it; otherwise this test is skipped.
const node16 = process.env["MIXCOMPANION_NODE16"];
test(
  "the link bundle runs on Node 16",
  { skip: node16 === undefined ? "set MIXCOMPANION_NODE16 to a Node 16 binary" : false },
  () => {
    const result = runBundle(node16 ?? "");
    assert.equal(result.status, 0, result.stderr);
    assert.match(result.stdout + result.stderr, /max-api/);
  },
);
