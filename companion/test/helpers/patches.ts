// Patch fixtures (F7 plan Phase 5), which Phase 6's Python store replays. A case's files are
// companion/fixtures/patches/<tree>/<case>.{patch,new}.json. Its base is the tree's expected
// snapshot, fixtures/lom/<tree>.expected.json, so no case repeats it. Tests compare against them;
// UPDATE_PATCH_FIXTURES=1 rewrites them.
import assert from "node:assert/strict";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";

import { LOM_FIXTURES } from "../fakes/fake-live";

export const PATCH_FIXTURES = join(LOM_FIXTURES, "..", "patches");

/** Checks a case against its fixture files, or writes them when updating. old must be the tree's expected snapshot. */
export function checkPatchFixture(tree: string, name: string, old: unknown, patch: unknown, next: unknown): void {
  const base = join(LOM_FIXTURES, `${tree}.expected.json`);
  assert.deepEqual(old, JSON.parse(readFileSync(base, "utf8")), `the case starts from ${tree}.expected.json`);
  const dir = join(PATCH_FIXTURES, tree);
  const parts = { patch, new: next } as const;
  for (const part of ["patch", "new"] as const) {
    const path = join(dir, `${name}.${part}.json`);
    if (process.env.UPDATE_PATCH_FIXTURES === "1") {
      mkdirSync(dir, { recursive: true });
      writeFileSync(path, JSON.stringify(parts[part], null, 2) + "\n");
      continue;
    }
    assert.ok(existsSync(path), `${path} is missing; run UPDATE_PATCH_FIXTURES=1 npm test`);
    assert.deepEqual(parts[part], JSON.parse(readFileSync(path, "utf8")), `${tree}/${name}.${part}.json`);
  }
}
