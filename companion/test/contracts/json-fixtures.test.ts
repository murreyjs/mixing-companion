// Every JSON fixture in schemas/fixtures is checked against its schema with Ajv (F2).
// Layout and the cases.json manifest are described in docs/contracts/README.md. Documentation
// examples in schemas/<contract>/<version>/examples/*.json are valid fixtures for <contract>.schema.json.

import assert from "node:assert/strict";
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { basename, dirname, join, relative } from "node:path";
import { test } from "node:test";

import Ajv2020 from "ajv/dist/2020";
import type { ErrorObject } from "ajv/dist/2020";
import addFormats from "ajv-formats";

// Compiled into build/test/test/contracts/, so the repo root is five levels up.
const REPO_ROOT = join(__dirname, "..", "..", "..", "..", "..");
const SCHEMAS = join(REPO_ROOT, "schemas");
const FIXTURES = join(SCHEMAS, "fixtures");
const ID_BASE = "https://mixcompanion.invalid/schemas/";

interface Case {
  pointer: string;
  reason: string;
}

function readJson(path: string): unknown {
  return JSON.parse(readFileSync(path, "utf8"));
}

function subdirs(path: string): string[] {
  if (!existsSync(path)) return [];
  return readdirSync(path)
    .map((name) => join(path, name))
    .filter((p) => statSync(p).isDirectory())
    .sort();
}

function schemaFiles(): string[] {
  const files: string[] = [];
  for (const contract of subdirs(SCHEMAS)) {
    if (basename(contract) === "fixtures") continue;
    for (const version of subdirs(contract)) {
      for (const name of readdirSync(version).sort()) {
        if (name.endsWith(".schema.json")) files.push(join(version, name));
      }
    }
  }
  return files;
}

/** Binary frame fixtures (.bin + .expected.json) are checked by the Python and C++ codec tests. */
function isBinaryDir(dir: string): boolean {
  return readdirSync(dir).some((name) => name.endsWith(".bin"));
}

/** Folders schemas/fixtures/<kind>/<contract>/<version>/<schema-name>/ holding JSON fixtures. */
function fixtureDirs(kind: "valid" | "invalid"): string[] {
  return subdirs(join(FIXTURES, kind))
    .flatMap((c) => subdirs(c).flatMap((v) => subdirs(v)))
    .filter((dir) => !isBinaryDir(dir));
}

function fixtureFiles(dir: string): string[] {
  return readdirSync(dir)
    .filter((name) => name.endsWith(".json") && name !== "cases.json")
    .sort()
    .map((name) => join(dir, name));
}

function schemaIdFor(dir: string): string {
  const name = basename(dir);
  const version = basename(dirname(dir));
  const contract = basename(dirname(dirname(dir)));
  return `${ID_BASE}${contract}/${version}/${name}.schema.json`;
}

function makeAjv(): Ajv2020 {
  const ajv = new Ajv2020({ allErrors: true, strict: true, discriminator: true });
  addFormats(ajv);
  for (const file of schemaFiles()) {
    ajv.addSchema(readJson(file) as object);
  }
  return ajv;
}

const ajv = makeAjv();

function validate(schemaId: string, data: unknown): ErrorObject[] {
  const check = ajv.getSchema(schemaId);
  assert.ok(check, `no schema ${schemaId}`);
  return check(data) ? [] : (check.errors ?? []);
}

test("every fixture folder names an existing schema", () => {
  for (const dir of [...fixtureDirs("valid"), ...fixtureDirs("invalid")]) {
    assert.ok(ajv.getSchema(schemaIdFor(dir)), `${relative(FIXTURES, dir)}: no schema`);
  }
});

for (const dir of fixtureDirs("valid")) {
  for (const file of fixtureFiles(dir)) {
    test(`valid: ${relative(FIXTURES, file)}`, () => {
      assert.deepEqual(validate(schemaIdFor(dir), readJson(file)), []);
    });
  }
}

/** schemas/<contract>/<version>/examples/*.json, paired with the contract's main schema id. */
function examples(): [string, string][] {
  const found: [string, string][] = [];
  for (const contract of subdirs(SCHEMAS)) {
    for (const version of subdirs(contract)) {
      const dir = join(version, "examples");
      if (!existsSync(dir)) continue;
      const name = basename(contract);
      const id = `${ID_BASE}${name}/${basename(version)}/${name}.schema.json`;
      for (const file of fixtureFiles(dir)) found.push([file, id]);
    }
  }
  return found;
}

for (const [file, schemaId] of examples()) {
  test(`example: ${relative(SCHEMAS, file)}`, () => {
    assert.deepEqual(validate(schemaId, readJson(file)), []);
  });
}

for (const dir of fixtureDirs("invalid")) {
  const manifest = join(dir, "cases.json");
  const cases = existsSync(manifest) ? (readJson(manifest) as Record<string, Case>) : {};

  test(`manifest: ${relative(FIXTURES, dir)}`, () => {
    assert.ok(existsSync(manifest), "missing cases.json");
    const files = fixtureFiles(dir).map((f) => basename(f));
    assert.deepEqual(Object.keys(cases).sort(), files);
  });

  for (const file of fixtureFiles(dir)) {
    test(`invalid: ${relative(FIXTURES, file)}`, () => {
      const errors = validate(schemaIdFor(dir), readJson(file));
      assert.ok(errors.length > 0, "fixture was accepted");
      const expected = cases[basename(file)]?.pointer;
      assert.ok(expected !== undefined, "no manifest entry");
      const reported = errors.map((e) => e.instancePath);
      assert.ok(
        reported.includes(expected),
        `expected an error at "${expected}", got ${JSON.stringify(reported)}`,
      );
    });
  }
}
