// Assumption checks (F7 goals.md Decision 15). A check that fails reports an event here. The
// first event for a code is sent at once; later ones update its count and go out at most once
// a minute. Plain objects only: [js] is ES5 (ADR-007).
import type { DiagnosticMessage } from "../contracts";

import { DEVICE_PROTOCOL_VERSION } from "./protocol";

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

interface Entry {
  /** The latest event, whose observed value and detail are sent. */
  event: DiagnosticEvent;
  count: number;
  firstSeen: number;
  lastSeen: number;
  lastSent: number;
  pending: boolean;
  /** A flush is scheduled for when this entry's minute ends. */
  timer: boolean;
}

/** RFC 3339 UTC, to the second (the Python model doesn't round-trip milliseconds). */
function toSecond(ms: number): string {
  return new Date(Math.floor(ms / 1000) * 1000).toISOString().replace(".000Z", "Z");
}

export class Diagnostics {
  private readonly entries: { [code: string]: Entry } = {};
  private readonly codes: string[] = [];

  constructor(
    private readonly now: () => number,
    private readonly send: (message: DiagnosticMessage) => void,
    /** Runs flush() later. Without it, pending counts go out only when flush() is called. */
    private readonly schedule?: (fn: () => void, delayMs: number) => void,
  ) {}

  /** Records one occurrence of a failed check. */
  report(event: DiagnosticEvent): void {
    const now = this.now();
    if (!Object.prototype.hasOwnProperty.call(this.entries, event.code)) {
      const entry: Entry = { event, count: 1, firstSeen: now, lastSeen: now, lastSent: now, pending: false, timer: false };
      this.entries[event.code] = entry;
      this.codes.push(event.code);
      this.emit(entry, now);
      return;
    }
    const entry = this.entries[event.code];
    if (entry === undefined) return;
    entry.event = event;
    entry.count += 1;
    entry.lastSeen = now;
    entry.pending = true;
    if (now - entry.lastSent >= DIAGNOSTIC_INTERVAL_MS) {
      this.emit(entry, now);
    } else if (this.schedule !== undefined && !entry.timer) {
      entry.timer = true;
      this.schedule(() => {
        entry.timer = false;
        this.flush();
      }, entry.lastSent + DIAGNOSTIC_INTERVAL_MS - now);
    }
  }

  /** Sends updated counts whose minute has passed. */
  flush(): void {
    const now = this.now();
    for (const code of this.codes) {
      const entry = this.entries[code];
      if (entry?.pending && now - entry.lastSent >= DIAGNOSTIC_INTERVAL_MS) this.emit(entry, now);
    }
  }

  private emit(entry: Entry, now: number): void {
    entry.lastSent = now;
    entry.pending = false;
    const event = entry.event;
    const message: DiagnosticMessage = {
      schema_version: DEVICE_PROTOCOL_VERSION,
      type: "diagnostic",
      code: event.code,
      decision: event.decision,
      severity: event.severity,
      observed: event.observed,
      limit: event.limit,
      count: entry.count,
      first_seen: toSecond(entry.firstSeen),
      last_seen: toSecond(entry.lastSeen),
    };
    if (event.detail !== undefined) message.detail = event.detail;
    this.send(message);
  }
}
