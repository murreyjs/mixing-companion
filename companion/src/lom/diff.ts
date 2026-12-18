// Snapshot diffs as RFC 6902 patches (F7 goals.md Decision 7, plan Phase 5). Objects are diffed
// by key and arrays by position, so a move becomes replaces. Only add, remove and replace are
// emitted. Plain objects and arrays only: [js] is ES5 (ADR-007).

export type PatchOperation =
  | { op: "add"; path: string; value: unknown }
  | { op: "remove"; path: string }
  | { op: "replace"; path: string; value: unknown };

/** One RFC 6901 reference token: "~" becomes "~0" and "/" becomes "~1". */
export function escapeToken(token: string): string {
  throw new Error("not implemented: escapeToken(" + token + ")");
}

/** The operations that turn before into after. Neither argument is changed. */
export function diff(before: unknown, after: unknown): PatchOperation[] {
  throw new Error("not implemented: diff of " + typeof before + " and " + typeof after);
}
