// Patch fixtures (F7 plan Phase 5): companion/fixtures/patches/<case>.{old,patch,new}.json, which
// Phase 6's Python store replays. Tests compare against them; UPDATE_PATCH_FIXTURES=1 rewrites them.
import assert from "node:assert/strict";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";

import { LOM_FIXTURES } from "../fakes/fake-live";

export const PATCH_FIXTURES = join(LOM_FIXTURES, "..", "patches");

function file(name: string, part: "old" | "patch" | "new"): string {
  return join(PATCH_FIXTURES, `${name}.${part}.json`);
}

/** Checks old, patch and new against the case's fixture files, or writes them when updating. */
export function checkPatchFixture(name: string, old: unknown, patch: unknown, next: unknown): void {
  const parts = { old, patch, new: next } as const;
  for (const part of ["old", "patch", "new"] as const) {
    const path = file(name, part);
    if (process.env.UPDATE_PATCH_FIXTURES === "1") {
      writeFileSync(path, JSON.stringify(parts[part], null, 2) + "\n");
      continue;
    }
    assert.ok(existsSync(path), `${path} is missing; run UPDATE_PATCH_FIXTURES=1 npm test`);
    assert.deepEqual(parts[part], JSON.parse(readFileSync(path, "utf8")), `${name}.${part}.json`);
  }
}
