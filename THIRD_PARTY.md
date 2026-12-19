# Third-party dependencies

Every direct dependency, its license, and how it's used (F1, `docs/IMPLEMENTATION.md` §3). Transitive dependencies aren't listed.

`tools/check_third_party.py` runs in CI and fails when a direct dependency in `analyzer/pyproject.toml`, `companion/package.json` or `probe/CMakeLists.txt` has no row here, or a row's dependency is gone. A row belongs to a component when its Component cell starts with `analyzer`, `companion` or `probe`. Other rows are checked by hand.

## JUCE license tier

The probe uses JUCE 8 under the free **Starter** tier of the [JUCE 8 End User Licence Agreement](https://juce.com/legal/juce-8-licence/) (checked 2026-12-02; the EULA's latest changelog entry is 17 July 2025). This resolves `docs/IMPLEMENTATION.md` §6 open question 14 for v1, which is personal use only.

- **Eligibility:** annual revenue or funding up to USD 20,000 over the previous 12 months, from all sources (clause 1.2.1).
- **Notices:** no splash screen or "Made with JUCE" requirement. JUCE's copyright and trademark notices must stay intact (clause 2.9).
- **Distribution:** Starter allows distributing products you own (clause 1.9), but the product can't be put under a copyleft license that would require disclosing JUCE source (clause 2.3). Distribution (F12) reopens this question.

JUCE is also available under AGPLv3, which this project doesn't use.

## Dependencies

| Dependency | Component | License | How it's used |
| --- | --- | --- | --- |
| [JUCE](https://juce.com) | probe | JUCE 8 EULA, Starter tier (see above). Bundled modules carry their own permissive licenses (listed in JUCE's `LICENSE.md`). | Plug-in framework. Fetched by CMake `FetchContent`, pinned to 8.0.17-security by hash. Compiled into the probe. |
| [pydantic](https://docs.pydantic.dev) | analyzer | MIT | Runtime models generated from `schemas/` (F2). |
| [numpy](https://numpy.org) | analyzer | BSD-3-Clause (wheels bundle OpenBLAS and other code under 0BSD, MIT, Zlib and CC0-1.0) | Sample arrays in the capture receiver and aligner (F3), and arrays and DSP for the measurements (F4). Also used by `tools/measure_alignment.py`. |
| [scipy](https://scipy.org) | analyzer | BSD-3-Clause (wheels bundle code under other permissive licenses, listed in its `LICENSE.txt`) | Filter design and filtering (`scipy.signal`) for loudness, band energies and transients (F4). |
| [soundfile](https://github.com/bastibe/python-soundfile) | analyzer | BSD-3-Clause. Its macOS and Windows wheels bundle [libsndfile](https://libsndfile.github.io/libsndfile/) (LGPL-2.1-or-later) as a separate shared library. | Writes the capture's 32-bit float WAVs (F3) and reads audio files for analysis (F4). Also used by `tools/measure_alignment.py`. |
| [mcp](https://github.com/modelcontextprotocol/python-sdk) | analyzer | MIT | The official MCP Python SDK (2.x): the MCP server, its streamable HTTP transport and the client (F6). Brings in `mcp-types`, `httpx2`, `sse-starlette`, `pyjwt`, `cryptography`, `opentelemetry-api` and others, which aren't used directly. |
| [uvicorn](https://www.uvicorn.org) | analyzer | BSD-3-Clause | Runs the daemon's HTTP server on `127.0.0.1` (`mixcompanion serve`, F6). |
| [starlette](https://www.starlette.io) | analyzer | BSD-3-Clause | The daemon's ASGI app, which the MCP SDK builds on, and its `/health` route (F6). |
| [anyio](https://anyio.readthedocs.io) | analyzer | MIT | Runs the CPU-bound tool calls in worker threads (F6). The MCP SDK is built on it too. |
| [pyloudnorm](https://github.com/csteinmetz1/pyloudnorm) | analyzer (dev) | MIT | Test-only oracle for integrated loudness (F4 Decision 3). Not used at runtime. |
| [websockets](https://github.com/python-websockets/websockets) | analyzer | BSD-3-Clause | WebSocket server for the companion device's link, on 127.0.0.1 (F7). |
| [jsonschema](https://github.com/python-jsonschema/jsonschema) | analyzer (dev) | MIT | Validates contract fixtures against the JSON Schemas (2020-12). The `format-nongpl` extra adds format checks (date-time, URI) with non-GPL libraries only. |
| [datamodel-code-generator](https://github.com/koxudaxi/datamodel-code-generator) | analyzer (dev) | MIT | Generates the pydantic models in `analyzer/src/mixcompanion/contracts/generated/` from `schemas/`, run by `tools/codegen.sh`. |
| [Catch2](https://github.com/catchorg/Catch2) | probe (test) | BSL-1.0 | Test framework for the probe's contract tests (F2). Fetched by CMake `FetchContent`, pinned to v3.16.1 by hash. Not linked into the plug-in. |
| [nlohmann_json](https://github.com/nlohmann/json) | probe (test) | MIT | Reads the frame fixtures' JSON sidecars in the contract tests (F2). Fetched by CMake `FetchContent`, pinned to v3.12.0 by hash. Not linked into the plug-in. |
| [hypothesis](https://hypothesis.works) | analyzer (dev) | MPL-2.0 | Property tests for the capture aligner (F3) and the measurements (F4). Not shipped. |
| [pytest](https://pytest.org) | analyzer (dev) | MIT | Test runner. |
| [pytest-cov](https://github.com/pytest-dev/pytest-cov) | analyzer (dev) | MIT | Coverage measurement and the 50% floor. |
| [ruff](https://github.com/astral-sh/ruff) | analyzer (dev) | MIT | Lint and format. |
| [pyright](https://github.com/microsoft/pyright) | analyzer (dev) | MIT | Static type checks (strict). |
| [typescript](https://www.typescriptlang.org) | companion (dev) | Apache-2.0 | Compiler, pinned to 5.9 for the ES5 target (F1 Decision 14). |
| [rollup](https://rollupjs.org) | companion (dev) | MIT | Bundles `src/lom/` into one ES5 script for `[js]`. |
| [@rollup/plugin-typescript](https://github.com/rollup/plugins/tree/master/packages/typescript) | companion (dev) | MIT | TypeScript support for rollup. |
| [tslib](https://github.com/microsoft/tslib) | companion (dev) | 0BSD | TypeScript helper runtime, required by the rollup plugin. |
| [es-check](https://github.com/yowainwright/es-check) | companion (dev) | MIT | Checks the `[js]` bundle is ES5. |
| [eslint](https://eslint.org) | companion (dev) | MIT | Linter. |
| [@eslint/js](https://eslint.org) | companion (dev) | MIT | ESLint's recommended rules. |
| [typescript-eslint](https://typescript-eslint.io) | companion (dev) | MIT | TypeScript rules for ESLint (strict, type-checked). |
| [@types/node](https://github.com/DefinitelyTyped/DefinitelyTyped/tree/master/types/node) | companion (dev) | MIT | Node 16 type definitions for `src/link/` and the tests. |
| [ajv](https://ajv.js.org) | companion | MIT (its dependency fast-uri is BSD-3-Clause) | Validates device-protocol messages at runtime in `src/link/` (F7), and contract fixtures against the JSON Schemas (2020-12) in the companion tests. Bundled into `dist/link/link.js`. |
| [ajv-formats](https://github.com/ajv-validator/ajv-formats) | companion | MIT | Format checks (date-time, UUID) for Ajv, at runtime in `src/link/` (F7) and in the tests. Bundled into `dist/link/link.js`. |
| [ws](https://github.com/websockets/ws) | companion | MIT | WebSocket client from the device's `[node.script]` to the service (F7). Supports Node ≥ 10, so it runs on Max 8.5's Node 16.6. Bundled into `dist/link/link.js` without its optional native add-ons. |
| [@rollup/plugin-node-resolve](https://github.com/rollup/plugins/tree/master/packages/node-resolve) | companion (dev) | MIT | Resolves `node_modules` imports when bundling `src/link/` (F7). |
| [@rollup/plugin-commonjs](https://github.com/rollup/plugins/tree/master/packages/commonjs) | companion (dev) | MIT | Converts the link's CommonJS dependencies (`ws`, `ajv`) for rollup (F7). |
| [@rollup/plugin-json](https://github.com/rollup/plugins/tree/master/packages/json) | companion (dev) | MIT | Inlines the JSON Schemas and Ajv's JSON files into the link bundle (F7). |
| [@types/ws](https://github.com/DefinitelyTyped/DefinitelyTyped/tree/master/types/ws) | companion (dev) | MIT | Type definitions for `ws`. |
| [json-schema-to-typescript](https://github.com/bcherny/json-schema-to-typescript) | companion (dev) | MIT | Generates the type-only files in `companion/src/contracts/generated/` from `schemas/`, run by `tools/codegen.sh`. |
| [LEAP](https://github.com/blunderstone/leap) | Repo-wide dev workflow (not shipped) | Apache-2.0. Copyright (c) 2026 Blunderstone LLC. LEAP™ is a Blunderstone LLC trademark. | Git submodule at `leap/`, tracking `main`. `tools/setup-leap.sh` links its agent skills into `.claude/commands/`. Its `kb/` templates shape `kb/`. |
| [pluginval](https://github.com/Tracktion/pluginval) | CI test tool (not shipped) | GPL-3.0 | Plug-in validator, run as a separate program on the built probe. Downloaded by `tools/fetch-pluginval.sh`, pinned to v1.0.4 by hash. Not linked into or distributed with the probe. |
| [clang-format](https://pypi.org/project/clang-format/) | Dev tool (not shipped) | Apache-2.0 | C++ format check, run through `uvx` by `tools/check-format.sh`, pinned to 23.1.5. |
| [uv](https://github.com/astral-sh/uv) | Dev tool (not shipped) | Apache-2.0 or MIT | Python version, environment and package manager for `analyzer/` and the tools scripts. |
