import { builtinModules } from "node:module";

import commonjs from "@rollup/plugin-commonjs";
import json from "@rollup/plugin-json";
import { nodeResolve } from "@rollup/plugin-node-resolve";
import typescript from "@rollup/plugin-typescript";

const NODE_BUILTINS = new Set(builtinModules);
const WS_OPTIONAL_ADDONS = new Set(["bufferutil", "utf-8-validate"]);

export default [
  /** Bundles src/lom into one ES5 script for Max's [js] object (ADR-007). */
  {
    input: "src/lom/main.ts",
    output: {
      file: "dist/lom/companion.js",
      format: "iife",
      // [js] calls global functions by message name, so main.ts's exports are forwarded from
      // globals outside the bundle. outlets is a [js] global, set before anything runs.
      name: "mixcompanion",
      banner: "outlets = 1;",
      footer: "function bang() {\n  mixcompanion.bang();\n}",
    },
    plugins: [typescript({ tsconfig: "./tsconfig.lom.json", noEmitOnError: true })],
  },
  /**
   * Bundles src/link with its dependencies (ws, ajv) and the JSON Schemas into one CommonJS
   * file for Node for Max, so the device needs no npm install in Max (F7 goals.md Decision 9).
   * Only Node built-ins, Max's max-api and ws's optional add-ons stay external.
   */
  {
    input: "src/link/main.ts",
    output: {
      file: "dist/link/link.js",
      format: "cjs",
    },
    external: (id) =>
      id === "max-api" || WS_OPTIONAL_ADDONS.has(id) || NODE_BUILTINS.has(id.replace(/^node:/, "")),
    plugins: [
      typescript({
        tsconfig: "./tsconfig.link.json",
        // tsconfig.link.json type-checks as Node16 CommonJS; rollup needs ES modules from tsc.
        module: "ESNext",
        moduleResolution: "Bundler",
        noEmitOnError: true,
      }),
      nodeResolve({ preferBuiltins: true }),
      // ws loads its optional native add-ons in try/catch and falls back to JavaScript when the
      // require throws. Those two requires stay as runtime requires, so they throw in Max as ws
      // expects. ("remove" would drop the throw too, and ws would then call the missing add-on.)
      commonjs({ ignoreTryCatch: (id) => WS_OPTIONAL_ADDONS.has(id) }),
      json(),
    ],
  },
];
