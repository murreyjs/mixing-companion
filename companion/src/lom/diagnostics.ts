// Assumption checks (F7 goals.md Decision 15). A check that fails reports an event here. The
// first event for a code is sent at once; later ones update its count and go out at most once
// a minute. Plain objects only: [js] is ES5 (ADR-007).
import { notImplemented } from "./stub";
import type { DiagnosticMessage } from "../contracts";

/** The shortest gap between two messages for one code. */
export const DIAGNOSTIC_INTERVAL_MS = 60000;

export interface DiagnosticEvent {
  code: string;
  decision: number;
  severity: "info" | "warn";
  observed: number | string;
  limit: number | string;
  detail?: string;
}

export class Diagnostics {
  constructor(
    private readonly now: () => number,
    private readonly send: (message: DiagnosticMessage) => void,
  ) {}

  /** Records one occurrence of a failed check. */
  report(event: DiagnosticEvent): void {
    throw notImplemented("Diagnostics.report", this.now, this.send, event.code);
  }

  /** Sends updated counts whose minute has passed. */
  flush(): void {
    throw notImplemented("Diagnostics.flush");
  }
}
