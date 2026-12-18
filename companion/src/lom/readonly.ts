// The read-only wrapper (REQ-4, ADR-001, F7 goals.md Decision 7). The rest of src/lom reaches
// Live only through it. set and call outside the lists below throw before they reach Live.
import type { LiveApi, LiveValue } from "./live";

/** The song's properties set_loop may change. Nothing else is ever set. */
const LOOP_PROPERTIES = ["loop_start", "loop_length", "loop"];
/** The song's transport calls, for play and stop. */
const SONG_CALLS = ["start_playing", "stop_playing"];
/** Read-only calls on live_app. */
const VERSION_CALLS = ["get_major_version", "get_minor_version", "get_bugfix_version"];

/** True for the only properties the product may set: the arrangement loop. */
export function isAllowedSet(path: string, property: string): boolean {
  return path === "live_set" && LOOP_PROPERTIES.indexOf(property) >= 0;
}

/** True for transport calls and read-only calls. */
export function isAllowedCall(path: string, fn: string): boolean {
  if (fn === "str_for_value") return true;
  if (path === "live_set") return SONG_CALLS.indexOf(fn) >= 0;
  if (path === "live_app") return VERSION_CALLS.indexOf(fn) >= 0;
  return false;
}

/** Wraps a LiveApi so that a disallowed set or call throws before it reaches Live. */
export function readOnly(live: LiveApi): LiveApi {
  return {
    get: (path, property) => live.get(path, property),
    set: (path, property, value) => {
      if (!isAllowedSet(path, property)) {
        throw new Error("read-only: set " + property + " on " + path + " is not allowed");
      }
      live.set(path, property, value);
    },
    call: (path, fn, ...args: LiveValue[]) => {
      if (!isAllowedCall(path, fn)) {
        throw new Error("read-only: call " + fn + " on " + path + " is not allowed");
      }
      return live.call(path, fn, ...args);
    },
    id: (path) => live.id(path),
    getChildren: (path, property) => live.getChildren(path, property),
    observe: (path, property, callback) => {
      const observer = live.observe(path, property, callback);
      return {
        call: (fn, ...args: LiveValue[]) => {
          if (!isAllowedCall(path, fn)) {
            throw new Error("read-only: call " + fn + " on " + path + " is not allowed");
          }
          return observer.call(fn, ...args);
        },
        release: () => {
          observer.release();
        },
      };
    },
  };
}
