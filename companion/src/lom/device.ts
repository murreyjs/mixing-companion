// The companion device's [js] side, independent of Max's globals so it runs under Node.
// main.ts wires it to LiveAPI, Task and outlet.
import { notImplemented } from "./stub";
import { Diagnostics } from "./diagnostics";
import type { LiveApi, Scheduler } from "./live";

export class Companion {
  readonly diagnostics: Diagnostics;

  constructor(
    private readonly live: LiveApi,
    private readonly scheduler: Scheduler,
    private readonly send: (json: string) => void,
    private readonly maxVersion: string,
  ) {
    this.diagnostics = new Diagnostics(
      () => scheduler.now(),
      (message) => {
        send(JSON.stringify(message));
      },
    );
  }

  /** On load (live.thisdevice's bang): reads the set in slices and sends a snapshot at revision 0. */
  load(): void {
    throw notImplemented("Companion.load", this.live, this.send, this.maxVersion);
  }
}
