// Live and Max versions, and the D6.untested_version check (F7 goals.md Decision 15).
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
  const parts: string[] = [];
  for (const fn of ["get_major_version", "get_minor_version", "get_bugfix_version"]) {
    parts.push(live.call("live_app", fn).join(" "));
  }
  const liveVersion = parts.join(".");
  if (liveVersion !== TESTED_LIVE_VERSION || maxVersion !== TESTED_MAX_VERSION) {
    diagnostics.report({
      code: "D6.untested_version",
      decision: 6,
      severity: "info",
      observed: "Live " + liveVersion + ", Max " + maxVersion,
      limit: "Live " + TESTED_LIVE_VERSION + ", Max " + TESTED_MAX_VERSION,
    });
  }
  return { live_version: liveVersion, max_version: maxVersion };
}
