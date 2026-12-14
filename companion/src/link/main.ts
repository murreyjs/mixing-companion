// Entry point for Node for Max ([node.script]). Bundled into dist/link/link.js (F7 goals.md
// Decision 9). The WebSocket link and command handling arrive in F7 Phase 7.

/** The part of Max's max-api module the link uses. */
interface MaxApi {
  post(...args: unknown[]): void;
}

/** Max provides max-api only inside [node.script]; elsewhere this returns undefined. */
function loadMaxApi(): MaxApi | undefined {
  try {
    // Kept as a runtime require: max-api is external to the bundle (rollup.config.mjs).
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    return require("max-api") as MaxApi;
  } catch (error) {
    if ((error as { code?: unknown }).code === "MODULE_NOT_FOUND") {
      return undefined;
    }
    throw error;
  }
}

const maxApi = loadMaxApi();
if (maxApi === undefined) {
  console.log("mixcompanion link: max-api is missing, so this isn't running in Max's [node.script]. Exiting.");
} else {
  maxApi.post(`mixcompanion link on Node ${process.version}`);
}
