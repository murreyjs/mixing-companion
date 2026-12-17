// Live and Max versions, and the D6.untested_version check (F7 goals.md Decision 15).
import { notImplemented } from "./stub";
import type { Diagnostics } from "./diagnostics";
import type { LiveApi } from "./live";

/** The versions Phase 3 tested. */
export const TESTED_LIVE_VERSION = "11.3.43";
export const TESTED_MAX_VERSION = "8.5.8";

export interface Versions {
  live_version: string;
  max_version: string;
}

/** Reads Live's version, and reports D6.untested_version when either differs from Phase 3's. */
export function checkVersions(live: LiveApi, maxVersion: string, diagnostics: Diagnostics): Versions {
  throw notImplemented("checkVersions", live, diagnostics, maxVersion);
}
