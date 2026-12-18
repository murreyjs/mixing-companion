// A small RFC 6902 apply for tests (F7 plan Phase 5): add, remove and replace only, which is all
// the device emits. It works on a deep copy and throws on any path that doesn't resolve.
import type { PatchOperation } from "../../src/lom/diff";

type JsonObject = Record<string, unknown>;

function isObject(value: unknown): value is JsonObject {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function unescapeToken(token: string): string {
  return token.replace(/~1/g, "/").replace(/~0/g, "~");
}

function arrayIndex(list: unknown[], token: string, allowEnd: boolean): number {
  if (token === "-" && allowEnd) return list.length;
  if (!/^(0|[1-9][0-9]*)$/.test(token)) throw new Error(`json-patch: bad array index "${token}"`);
  const index = Number(token);
  if (index > list.length || (!allowEnd && index === list.length)) {
    throw new Error(`json-patch: index ${token} out of range`);
  }
  return index;
}

export function applyPatch<T>(document: T, operations: PatchOperation[]): T {
  let root: unknown = JSON.parse(JSON.stringify(document));
  for (const operation of operations) {
    if (operation.path === "") {
      if (operation.op === "remove") throw new Error("json-patch: can't remove the root");
      root = JSON.parse(JSON.stringify(operation.value));
      continue;
    }
    if (!operation.path.startsWith("/")) throw new Error(`json-patch: bad path "${operation.path}"`);
    const tokens = operation.path.slice(1).split("/").map(unescapeToken);
    const last = tokens.pop() ?? "";
    let parent: unknown = root;
    for (const token of tokens) {
      if (Array.isArray(parent)) parent = parent[arrayIndex(parent, token, false)];
      else if (isObject(parent) && Object.prototype.hasOwnProperty.call(parent, token)) parent = parent[token];
      else throw new Error(`json-patch: no "${token}" in ${operation.path}`);
    }
    if (!Array.isArray(parent) && !isObject(parent)) throw new Error(`json-patch: ${operation.path} has no parent`);
    const value = operation.op === "remove" ? undefined : (JSON.parse(JSON.stringify(operation.value)) as unknown);
    if (Array.isArray(parent)) {
      const index = arrayIndex(parent, last, operation.op === "add");
      if (operation.op === "add") parent.splice(index, 0, value);
      else if (operation.op === "remove") parent.splice(index, 1);
      else parent[index] = value;
    } else {
      const exists = Object.prototype.hasOwnProperty.call(parent, last);
      if (operation.op !== "add" && !exists) throw new Error(`json-patch: nothing at ${operation.path}`);
      if (operation.op === "remove") Reflect.deleteProperty(parent, last);
      else parent[last] = value;
    }
  }
  return root as T;
}
