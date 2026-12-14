# Companion device

Max for Live companion device for the AI Mixing Companion. TypeScript in two halves (`docs/IMPLEMENTATION.md` §2, ADR-007):

- `src/lom/`: Live API code for Max's `[js]` object. Rollup bundles it into one ES5 script, `dist/lom/companion.js`.
- `src/link/`: networking for Node for Max (`[node.script]`). Rollup bundles it with `ws`, `ajv` and the JSON Schemas into one CommonJS file, `dist/link/link.js`, so the device needs no `npm install` in Max. Only Node built-ins, Max's `max-api` and `ws`'s optional native add-ons stay external; `ws` falls back to JavaScript without the add-ons. Outside Max the bundle prints that `max-api` is missing and exits.
- `device/`: Max patch sources.

## Runtime targets

| Half | Runtime | Compile target |
| --- | --- | --- |
| `src/lom/` | `[js]` in Max 8, ES5 only | `ES5`, `lib: ["ES5"]`, no Node types |
| `src/link/` | Node for Max in Max 8.5, Node 16.6 | `ES2021`, `@types/node` 16 |

Live 11 bundles Max 8.5 ([Live 11 Technical FAQ](https://help.ableton.com/hc/en-us/articles/360019140859)). Max 8.5's Node for Max runs Node 16.6: the [Max 8.6.0 release notes](https://cycling74.com/releases/max/8.6.0) say 8.6 updated it "to Node v20.6 from the previous version of Node v16.6". Node 16 and its OpenSSL 1.1.1 have been out of support since September 2023, and Cycling '74 has no plans to update Node in Max 8.5 ([forum PSA](https://cycling74.com/forums/psa-using-nodescript-in-live-11-should-be-avoided-especially-for-networked-applications)). Packages that `src/link/` depends on must still run on Node 16 (`ws` 8 supports Node 10 and later). Set `MIXCOMPANION_NODE16` to a Node 16 binary and `npm test` also runs the link bundle on it.

TypeScript is pinned to 5.9: TypeScript 6 deprecates `target: ES5` and TypeScript 7 removes it (goals Decision 14 of F1).

## Build and test

Run from `companion/` with Node 22 (`.nvmrc`):

```sh
npm ci              # install dev tools
npm run build       # dist/lom/companion.js (ES5) and dist/link/link.js
npm test            # compiles to build/test, runs node:test
npm run lint        # eslint, strict type-checked rules
npm run typecheck   # tsc --noEmit for lom, link and tests
npm run check:es5   # es-check es5 on the [js] bundle (run after build)
```
