// The read-only wrapper (REQ-4, ADR-001, F7 goals.md Decision 7). The rest of src/lom reaches
// Live only through it. set and call outside the lists below throw.
import { notImplemented } from "./stub";
import type { LiveApi } from "./live";

/** True for the only properties the product may set: the arrangement loop. */
export function isAllowedSet(path: string, property: string): boolean {
  throw notImplemented("isAllowedSet", path, property);
}

/** True for transport calls and read-only calls. */
export function isAllowedCall(path: string, fn: string): boolean {
  throw notImplemented("isAllowedCall", path, fn);
}

/** Wraps a LiveApi so that a disallowed set or call throws before it reaches Live. */
export function readOnly(live: LiveApi): LiveApi {
  throw notImplemented("readOnly", live);
}
