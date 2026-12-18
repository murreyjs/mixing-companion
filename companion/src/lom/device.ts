// The companion device's [js] side, independent of Max's globals so it runs under Node.
// main.ts wires it to LiveAPI, Task and outlet.
import { Diagnostics } from "./diagnostics";
import type { LiveApi, Scheduler } from "./live";
import { encodeSnapshot } from "./messages";
import { readOnly } from "./readonly";
import { SLICE_BUDGET_MS, readSliced } from "./snapshot";
import { checkVersions } from "./versions";
import type { Versions } from "./versions";

export class Companion {
  readonly diagnostics: Diagnostics;
  /** Live's and Max's versions, read on load. The hello message (Phase 7) carries them. */
  versions: Versions | undefined;
  private readonly live: LiveApi;

  constructor(
    live: LiveApi,
    private readonly scheduler: Scheduler,
    private readonly send: (json: string) => void,
    private readonly maxVersion: string,
    /** A line for the Max console. */
    private readonly log: (line: string) => void = () => undefined,
  ) {
    // The only way src/lom reaches Live (REQ-4).
    this.live = readOnly(live);
    this.diagnostics = new Diagnostics(
      () => scheduler.now(),
      (message) => {
        send(JSON.stringify(message));
      },
    );
  }

  /** On load (live.thisdevice's bang): reads the set in slices and sends a snapshot at revision 0. */
  load(): void {
    this.versions = checkVersions(this.live, this.maxVersion, this.diagnostics);
    readSliced(this.live, this.scheduler, this.diagnostics, SLICE_BUDGET_MS, (snapshot) => {
      this.send(encodeSnapshot(snapshot, 0, this.diagnostics));
    });
  }
}
