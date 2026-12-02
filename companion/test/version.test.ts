import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";

import { COMPANION_VERSION } from "../src/lom/version";

// Compiled into build/test/test/, so package.json is three levels up.
const packageJson = JSON.parse(
  readFileSync(join(__dirname, "..", "..", "..", "package.json"), "utf8"),
) as { version: string };

test("COMPANION_VERSION matches package.json", () => {
  assert.equal(COMPANION_VERSION, packageJson.version);
});
