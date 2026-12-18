// Snapshot diffs as RFC 6902 patches (F7 goals.md Decision 7, plan Phase 5). Objects are diffed
// by key and arrays by position, so a move becomes replaces. Only add, remove and replace are
// emitted. Plain objects and arrays only: [js] is ES5 (ADR-007).

export type PatchOperation =
  | { op: "add"; path: string; value: unknown }
  | { op: "remove"; path: string }
  | { op: "replace"; path: string; value: unknown };

type JsonObject = { [key: string]: unknown };

function isObject(value: unknown): value is JsonObject {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function has(object: JsonObject, key: string): boolean {
  return Object.prototype.hasOwnProperty.call(object, key);
}

/** A deep copy, so a patch never shares objects with the snapshot it came from. */
function clone(value: unknown): unknown {
  return value === undefined ? undefined : JSON.parse(JSON.stringify(value));
}

/** One RFC 6901 reference token: "~" becomes "~0" and "/" becomes "~1". */
export function escapeToken(token: string): string {
  return token.replace(/~/g, "~0").replace(/\//g, "~1");
}

function diffArrays(before: unknown[], after: unknown[], path: string, out: PatchOperation[]): void {
  const common = Math.min(before.length, after.length);
  for (let i = 0; i < common; i++) walk(before[i], after[i], path + "/" + String(i), out);
  for (let i = common; i < after.length; i++) {
    out.push({ op: "add", path: path + "/" + String(i), value: clone(after[i]) });
  }
  // Highest index first, so each remove leaves the lower indexes in place.
  for (let i = before.length - 1; i >= common; i--) out.push({ op: "remove", path: path + "/" + String(i) });
}

function diffObjects(before: JsonObject, after: JsonObject, path: string, out: PatchOperation[]): void {
  for (const key of Object.keys(before)) {
    const child = path + "/" + escapeToken(key);
    if (has(after, key)) walk(before[key], after[key], child, out);
    else out.push({ op: "remove", path: child });
  }
  for (const key of Object.keys(after)) {
    if (!has(before, key)) out.push({ op: "add", path: path + "/" + escapeToken(key), value: clone(after[key]) });
  }
}

function walk(before: unknown, after: unknown, path: string, out: PatchOperation[]): void {
  if (Array.isArray(before) && Array.isArray(after)) {
    diffArrays(before, after, path, out);
  } else if (isObject(before) && isObject(after)) {
    diffObjects(before, after, path, out);
  } else if (before !== after) {
    out.push({ op: "replace", path, value: clone(after) });
  }
}

/**
 * The operations that turn before into after. Neither argument is changed. path is where they
 * sit in a larger document, so a part can be diffed on its own.
 */
export function diff(before: unknown, after: unknown, path = ""): PatchOperation[] {
  const out: PatchOperation[] = [];
  walk(before, after, path, out);
  return out;
}
