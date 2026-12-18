// Entry point for Max's [js] object, bundled to ES5 by rollup (ADR-007). Rollup's footer
// defines the global bang() that Max calls, which forwards here (rollup.config.mjs).
import { Companion } from "./device";
import { MaxLiveApi, MaxScheduler, maxVersion } from "./max-live";
import { COMPANION_VERSION } from "./version";

post("mixcompanion lom " + COMPANION_VERSION + "\n");

let companion: Companion | undefined;

/** live.thisdevice's bang: the Live API is ready. Reads the set, sends a snapshot, and observes it. */
export function bang(): void {
  companion = new Companion(
    new MaxLiveApi(),
    new MaxScheduler(),
    (json) => {
      outlet(0, json);
    },
    maxVersion(),
    (line) => {
      post(line + "\n");
    },
  );
  companion.load();
}
