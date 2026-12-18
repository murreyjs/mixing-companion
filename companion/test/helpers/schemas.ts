// Ajv over every schema in schemas/, for tests that validate what the companion produces.
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";

import Ajv2020 from "ajv/dist/2020";
import type { ErrorObject } from "ajv/dist/2020";
import addFormats from "ajv-formats";

// Compiled into build/test/test/helpers/, so the repo root is five levels up.
const SCHEMAS = join(__dirname, "..", "..", "..", "..", "..", "schemas");
const ID_BASE = "https://mixcompanion.invalid/schemas/";

export const SNAPSHOT_SCHEMA = `${ID_BASE}snapshot/v0/snapshot.schema.json`;
export const SNAPSHOT_MESSAGE_SCHEMA = `${ID_BASE}device-protocol/v0/snapshot.schema.json`;
export const DIAGNOSTIC_SCHEMA = `${ID_BASE}device-protocol/v0/diagnostic.schema.json`;
export const DEVICE_MESSAGE_SCHEMA = `${ID_BASE}device-protocol/v0/device-message.schema.json`;
export const JSON_PATCH_SCHEMA = `${ID_BASE}device-protocol/v0/json-patch.schema.json`;

function makeAjv(): Ajv2020 {
  const ajv = new Ajv2020({ allErrors: true, strict: true, discriminator: true });
  addFormats(ajv);
  for (const contract of readdirSync(SCHEMAS)) {
    if (contract === "fixtures") continue;
    const contractDir = join(SCHEMAS, contract);
    if (!statSync(contractDir).isDirectory()) continue;
    for (const version of readdirSync(contractDir)) {
      const dir = join(contractDir, version);
      for (const name of readdirSync(dir)) {
        if (name.endsWith(".schema.json")) {
          ajv.addSchema(JSON.parse(readFileSync(join(dir, name), "utf8")) as object);
        }
      }
    }
  }
  return ajv;
}

const ajv = makeAjv();

export function schemaErrors(schemaId: string, data: unknown): ErrorObject[] {
  const check = ajv.getSchema(schemaId);
  if (!check) throw new Error(`no schema ${schemaId}`);
  return check(data) ? [] : (check.errors ?? []);
}
