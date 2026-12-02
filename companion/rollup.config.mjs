import typescript from "@rollup/plugin-typescript";

/** Bundles src/lom into one ES5 script for Max's [js] object (ADR-007). */
export default {
  input: "src/lom/main.ts",
  output: {
    file: "dist/lom/companion.js",
    format: "iife",
  },
  plugins: [typescript({ tsconfig: "./tsconfig.lom.json", noEmitOnError: true })],
};
