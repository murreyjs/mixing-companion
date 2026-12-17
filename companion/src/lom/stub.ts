// Temporary for the Phase 4 RED commit: stubs throw this until GREEN replaces them.
export function notImplemented(name: string, ...args: unknown[]): Error {
  return new Error("not implemented: " + name + " (" + String(args.length) + " arguments)");
}
