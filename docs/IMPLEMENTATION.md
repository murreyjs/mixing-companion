# Mixing Companion: Implementation Guide

Nov 27, 2026 · @Joe

How to build the AI Mixing Companion from the decided architecture. Use this to write goals and plans per feature. Requirements are in the [PRD](PRD.md) and the reasons behind the architecture are in the [ADRs](ADR.md). ADR-005's four additions (the native-move trigger and the "shippable later" goal among them) were pending suggestions when this guide was written; they're now accepted in the ADR.

**Status of the measurement set:** the listening experiment (PRD milestone 1) is postponed. Every measurement below is a **placeholder**, built to the PRD list and versioned so it can be refined or dropped later. Until listening happens, golden tests and the synthetic-fault suite are the only quality gates.

**Re-planned, Dec 18, 2026:** the product is a personal tool, used from Claude Code only, and advice quality now comes first. A review found that the F5 report misses most of what an engineer hears first, and that letting the model choose what to measure is what made a manual claude.ai workflow useful. ADR-002 is amended (cite a finding or a measurement; derived plots allowed) and ADR-008 adds on-demand investigation. §3 inserts F6b–F6d before F7, and defers F11 and F12. The developer's own mixes, judged by ear (F6b), become the listening step.

## 0. Architecture recap

| Component | Runs where | Does | Never does |
| --- | --- | --- | --- |
| **Probe** (JUCE, VST3 + AU) | On each measured track in Live | Passes audio through untouched, copies it to a ring buffer, stamps it with song position, streams it to the service | Read session state, process audio, talk to the companion device |
| **Companion device** (Max for Live, on master) | In Live | Reads the session read-only through the Live API, keeps the snapshot current, runs play / stop / set loop on request | Write parameters, routing or clips |
| **Analyzer + MCP service** (Python, local) | Background process | Collects probe windows, measures, compares, builds the mix report, validates suggestions, exposes MCP tools | Hear anything the probes didn't send; act on the set except through the device's three transport calls |
| **LLM** (Claude Desktop / Claude Code in v1) | Outside the product | Reasons over report + snapshot + goal, cites finding IDs | See raw audio |

*Update, Dec 18, 2026:* the LLM runs in Claude Code only. It reads the report as an overview, then measures the stored capture through the investigation tools (ADR-008), and may look at derived plots. It cites finding or measurement IDs (ADR-002, amended).

Data flow for one question: `listen` (MCP) → service asks the device to set the loop and play → probes stream one loop pass → service asks the device to stop → measure → mix report → LLM → `validate_suggestions` → user turns knobs → `remeasure` → deltas.

*Update, Dec 18, 2026:* `listen` also stores the capture folder, and between the report and `validate_suggestions` the LLM calls investigation tools on it as the question needs.

## 1. Technology choices

Each choice is made for what the component needs.

| Component | Choice | Why |
| --- | --- | --- |
| Probe | **C++20, JUCE 8, CMake** (JUCE's CMake API) | Already decided in ADR-003. JUCE gives VST3 + AU from one codebase and an `AudioPlayHead` for song position. Use `juce::AbstractFifo` (or a lock-free SPSC ring) on the audio thread and a separate sender thread. No allocation, locks or I/O on the audio thread. |
| Probe tests | **Catch2** for units, **pluginval** for host-compliance checks, a **small JUCE console host** with a fake play head for end-to-end runs | pluginval is the standard plug-in conformance tool (GPL, but only used as a test tool). A custom host can script the transport, which a DAW can't do in CI. |
| Companion device | **Max for Live (.amxd)**. Live API access in **JavaScript** in `[js]` (ES5, on the Max 8 bundled with Live 11; see ADR-007). Networking in **Node for Max** (`[node.script]`) with a WebSocket client. | The Live API (`LiveAPI`) is only reachable from `js`/`v8`, and Node for Max is the only place in Max with a proper networking stack. Write both halves in **TypeScript**, compiled to ES5 for `[js]` and to Node for `[node.script]`, with types generated from the shared schemas. |
| Analyzer | **Python 3.12+**, managed with **uv**. numpy, scipy, librosa, pyloudnorm, soundfile. **pydantic v2** for models. **asyncio** for the probe socket server and the device WebSocket (`websockets`). | Decided in ADR-005; it has the best analysis libraries and is fastest to iterate on while the measurement set changes. |
| MCP | **Official MCP Python SDK** (`mcp`, FastMCP style) | Supported reference SDK. Tools, resources (knowledge base) and prompts (advice rules) come from one server. |
| Analyzer tests | **pytest**, **hypothesis** (property tests on DSP invariants), **syrupy** or plain JSON goldens | Standard. Property tests catch the "gain-invariant / time-shift-invariant" bugs golden tests miss. |
| Shared schemas | **JSON Schema 2020-12** as the single source of truth. Codegen: `datamodel-code-generator` → pydantic, `json-schema-to-typescript` → TS. The probe's binary framing is a short spec plus a hand-written C++ header, checked against binary fixture frames. | Language-neutral and versioned, which the "ship later" goal needs. JSON is also what the LLM reads, so the report needs no second encoding. |
| Lint / types | ruff + pyright (Python), clang-tidy + clang-format (C++), eslint + tsc strict (TS) |  |
| CI | GitHub Actions: macOS runner (probe AU + VST3, analyzer), Windows runner (probe VST3, analyzer), Linux (analyzer, schemas) | The probe must build on both desktop OSes from day one, because signing and notarization surprises show up late otherwise. |

## 2. Repo layout

```
mixing-companion/
├── docs/
│   ├── IMPLEMENTATION.md          # this file
│   ├── ADR.md                     # architecture decision records
│   ├── PRD.md                     # original requirements (partly superseded, see §7)
│   ├── README.md                  # doc index, precedence, Claude Docs originals
│   └── contracts/                 # prose specs that sit beside the schemas
├── schemas/                       # source of truth for every contract
│   ├── mix-report/v0/             # mix-report.schema.json + examples/
│   ├── snapshot/v0/               # session snapshot
│   ├── device-protocol/v0/        # device <-> service messages
│   ├── probe-protocol/v0/         # PROTOCOL.md, handshake.schema.json, frame layout, binary fixtures
│   ├── mcp/v0/                    # input/output schema per MCP tool
│   └── fixtures/                  # valid/ and invalid/ examples shared by all languages
├── probe/
│   ├── CMakeLists.txt
│   ├── src/                       # PluginProcessor, RingBuffer, Sender, Protocol.h
│   ├── tests/                     # Catch2 units (ring buffer, framing)
│   └── harness/                   # console host with scripted play head
├── companion/
│   ├── device/                    # .maxpat sources; frozen .amxd built for release
│   ├── src/lom/                   # TypeScript for [js] (ES5, ADR-007): snapshot, observers, transport
│   ├── src/link/                  # TypeScript for [node.script]: WebSocket to service
│   ├── test/                      # runs under Node against a fake LiveAPI
│   └── fixtures/                  # fake LOM trees (JSON)
├── analyzer/
│   ├── pyproject.toml
│   ├── src/mixcompanion/
│   │   ├── capture/               # probe server, window assembly, alignment
│   │   ├── session/               # device link, snapshot store, probe-to-track map
│   │   ├── measures/              # one module per per-track measurement
│   │   ├── relations/             # masking, reference delta
│   │   ├── report/                # findings, ranking, stable keys, deltas
│   │   ├── validator/
│   │   ├── mcp_server/            # tools, resources, prompts
│   │   └── cli.py                 # offline: wav files + snapshot -> report
│   └── tests/unit/
├── tests/                         # cross-component and language-neutral
│   ├── golden/                    # generated test audio + expected numbers per measurement
│   ├── faults/                    # synthetic-fault generator + expected findings
│   ├── contracts/                 # every language decodes every fixture identically
│   ├── e2e/                       # harness host -> probe -> service -> report
│   ├── live/                      # Live test sets (.als) + scripted smoke checklist
│   └── advice-eval/               # LLM runs over fault-suite reports
├── tools/                         # codegen, fixture generators, license audit
├── leap/                          # LEAP workflow tooling (git submodule; don't edit)
├── kb/                            # LEAP workflow files: feature goals, plans, summaries
├── .claude/commands/              # leap-* skill links, created by tools/setup-leap.sh (ignored)
├── README.md                      # project overview and component map
├── CLAUDE.md                      # rules for Claude Code in this repo
├── THIRD_PARTY.md                 # every dependency, its license, and how it's used
└── .github/workflows/
```

*Update, Dec 3, 2026 (F2):* all fixtures, the probe's binary frames included, live in `schemas/fixtures/{valid,invalid}/<contract>/v0/<schema-name>/`, so `probe-protocol/v0/` no longer has its own fixtures folder. The probe's contract tests are in `probe/tests/contracts/`. See [docs/contracts/README.md](contracts/README.md).

*Update, Dec 13, 2026 (F4):* `docs/` also holds [`measurements.md`](measurements.md), which defines each per-track measurement (units, version, `null` cases), the 31-band layout, and the offline track convention that `mixcompanion analyze` and F6's `analyze_files` share. Golden audio is in `tests/golden/audio/`, written by `tools/gen_golden.py`, with its expected values in `tests/golden/expected/` ([README](../tests/golden/README.md)).

*Update, Dec 16, 2026 (F5):* [`findings.md`](findings.md) defines the octave regions, masking, the reference relation, the finding rules, keys, ranking and the size budget. The synthetic-fault suite (§5) is in `tests/faults/`: a plain-numpy generator, the expected findings and a fixture snapshot ([README](../tests/faults/README.md)). Its audio is generated in the tests and not committed. Its regression tests are in `analyzer/tests/faults/`.

Golden audio is **generated by a script** from a fixed seed and committed with checksums. That keeps the fixtures redistributable and lets a native port re-use them. Real-world datasets (MUSDB18, MedleyDB, Mixing Secrets) stay outside the repo and are only used locally, because several are non-commercial.

## 3. Ordered feature list

The order puts the riskiest unknowns (getting time-aligned audio out of Live) early and ends each step with something you can use. "Touches" lists components: **P** probe, **D** companion device, **A** analyzer/MCP service, **S** schemas, **T** tests.

**Re-planned, Dec 18, 2026:** the riskiest unknown is now advice quality, not capture. The order from here is **F6b → F6c → F6d → F7 → F8 → F9**. Exported stems are test material for F6b–F6d only. The product flow stays probes plus device (ADR-003, ADR-004).

- **Absorbed or parked:** F5b becomes an on-demand masking tool in F6d. F10 is partly replaced by F6b and F6d. F11 and F12 are deferred indefinitely.
- **No longer due:** the Windows and AU checks deferred from F3 and F6, and a green CI run "before F12". CI keeps running, but nothing waits on its Windows jobs.
- **Kept:** feature IDs, so existing records and branches stay valid. F7 is parked partway through its Phase 5 on `murreyjs/f7-companion-session-snapshot` and resumes after F6d.

### F1. Foundations

- **Goal:** a repo that builds, tests and records licenses on every push.
- **Touches:** all (skeletons only)
- **Done when:** CI builds an empty pass-through probe as VST3 on Windows and VST3 + AU on macOS, pluginval passes on it, `uv run pytest` passes, the TS build passes, and `THIRD_PARTY.md` lists JUCE's license tier plus every Python and npm dependency with its license.
- *Update, Dec 2, 2026:* CI verification is deferred. F1 ships the workflow (`.github/workflows/ci.yml`) and meets every criterion above by running the same checks locally. A green CI run waits for a later feature, and must happen before F12 at the latest.
- *Update, Dec 18, 2026:* no longer due, since F12 is deferred (§3 re-plan note).

### F2. Contracts v0

- **Goal:** the four contracts in §4 exist as schemas with examples, and every language reads them.
- **Touches:** S, T, plus generated types in A and D
- **Done when:** every fixture in `schemas/fixtures/valid` validates and every one in `invalid` is rejected, in Python, TypeScript and (for the probe frames) C++, all from one `tests/contracts` run.

### F3. Probe raw-mode capture (risk spike)

- **Goal:** probes on several tracks in Live stream time-stamped audio to a receiver that writes aligned WAVs.
- **Touches:** P, A (`capture/` only), T
- **Done when:** with probes on two tracks fed the same click, the captured windows line up within a stated tolerance (cross-correlation, no listening); the capture survives loop wrap, tempo changes and buffer-size changes; it runs in Live on macOS and Windows; and the harness host test passes in CI. **Usable:** capture any track's loop to WAV without exporting stems.
- Resolve here: probe-to-track identity, latency compensation across chain positions, socket vs shared memory (see §6).
- Fallback: if JUCE capture can't meet the alignment tolerance in Live, a Max for Live probe (`plugin~`, ADR-003's rejected alternative) is the fallback. It would also learn its own track through the Live API.
- *Update, Dec 13, 2026:* F3 is done, and the JUCE probe goes ahead. The fallback isn't needed.
  - **Result:** in Live 11.3 on macOS, probes line up at +0.0 samples against a ±1 sample tolerance, once a latency offset is applied (§6 Q2). That held at 44.1 and 48 kHz, at buffers of 64 to 1024, through tempo ramps both ways, and through a buffer change while playing.
  - **Harness:** the harness host test runs in CI on macOS and Windows, and the receiver's WAVs are bit-exact.
  - **Windows in Live is deferred.** The developer has Live only on macOS. Windows gets the build, pluginval and the harness test in CI. The in-Live click and identity checks on Windows wait for a Windows Live install, and must run before F12 at the latest.
  - **AU in Live is deferred to F12.** The AU passes `auval`, but macOS didn't register it for Live's scan. The developer uses VST3.
  - *Update, Dec 18, 2026:* the Windows-in-Live and AU-in-Live checks are no longer due. The developer uses macOS and VST3, and F12 is deferred.
  - **Identity isn't solved.** It moves to F7 (§6 Q1).
  - Records: `kb/feature/murreyjs/f3-probe-raw-capture/` (goals.md Decisions and phase-4-results.md).

### F4. Per-track measurements

- **Goal:** placeholder versions of loudness, crest factor, ~30-band spectrum, transients and stereo width/correlation, each with golden tests.
- **Touches:** A, T
- **Done when:** each measurement matches its golden numbers within tolerance, its invariants hold under property tests (gain shifts move dB values by exactly that gain, polarity flips the sign of correlation, and so on), and `mixcompanion analyze *.wav` prints a report that validates against the schema. **Usable:** a report on captured or exported stems.

### F5. Relations, findings and the fault suite

- **Goal:** pairwise masking, reference delta, ranked findings with stable keys, and the synthetic-fault suite as regression tests.
- **Touches:** A, T
- **Done when:** every fault class in the suite (§5) shows up as a top-ranked finding of the right type, on the right track(s) and band; a clean control set produces no finding above the severity threshold; and the report stays under its size budget (a few KB) for a 16-track set.
- *Update, Dec 16, 2026:* F5 is done apart from masking. Every non-masking fault ranks top of its type at severity 0.25 or more, and the clean controls raise no other finding at that level, with and without a reference. The 16-track default report is about 10 KB. Masking is deferred: the level-proximity placeholder can't tell the 6 dB bass boost from the clean mix's own overlaps, so its suite cases are strict xfails (§6 Q10, [findings.md § Masking](findings.md#masking)). Because the placeholder also fires on the clean mix, masking is off in reports until F5b passes the suite.

### F5b. Masking model

- *Update, Dec 18, 2026:* absorbed into F6d. Masking becomes an on-demand tool that reports overlaps as "possible", not a ranked finding that must pass the suite. The literature also finds that objective masking measures fit multitrack music poorly ([Hafezi & Reiss](https://www.aes.org/e-lib/browse.cfm?elib=17637)). The text below is kept for the record.

- *Added Dec 16, 2026 (F5 Phase 9):* owns the masking follow-up from F5. Due before F10, whose eval would otherwise score advice built on masking findings.
- **Goal:** a masking model that passes the fault suite, then masking back on in reports.
- **Touches:** A, T
- **Done when:** the masking suite cases (the bass boost in the kick's region, "no masking finding" on the three controls, and the masking key-stability case) pass with their xfails removed; masking is back in the default rule set and in `meta.measure_versions`; and the change and its version bump are in [findings.md](findings.md#masking). The model has to tell a sparse part under a sustained one from two sustained parts at similar levels, or the generated mix changes for reasons of its own, or both (§6 Q10).

### F6. MCP server, offline mode, and validator

- **Goal:** chat with Claude Code or Claude Desktop about a set of stems, with every suggestion checked.
- **Touches:** A, S, T
- **Done when:** `analyze_files`, `get_report`, `set_reference` and `validate_suggestions` work from MCP Inspector and from a scripted MCP client test; the validator rejects uncited suggestions, unknown finding IDs, devices not on the named track and (where the range is known) out-of-range values; and a server prompt tells the model to present only validated suggestions. **Usable:** the first real advice loop, using a hand-written or fixture snapshot.
- *Update, Dec 15, 2026:* F6 is built. How to run and connect it is in [mcp.md](mcp.md).
  - **Process model.** One daemon, `mixcompanion serve`, serves MCP over streamable HTTP on `127.0.0.1:47801`. Claude Desktop launches the stdio shim, `mixcompanion mcp`, which finds or starts the daemon (§6 Q6).
  - **Tools.** Only the four tools above are registered. `snapshot`, `listen` and `remeasure` come with F7 to F9, and knowledge-base resources with F10. MCP tools are at 0.2.0. F6's `goal_targets` are in mix report 0.4.0, after F5's 0.3.0.
  - **Checks.** The scripted client test passes over HTTP and through the shim, and MCP Inspector's CLI calls every tool (`tools/inspect_mcp.sh`). The validator has 100% branch coverage.
  - **Devices.** Offline stems without a snapshot have no devices, so the advice loop is tried against a fixture report and snapshot loaded into the store.
  - Records: `kb/feature/murreyjs/f6-mcp-service/` (goals.md Decisions).
- *Update, Dec 17, 2026:* **The daemon and shim on Windows are deferred.** The PR's Windows CI job found that both are POSIX-only:
  - **The daemon's liveness check terminates the process it checks.** `os.kill(pid, 0)` checks a pid on POSIX, but on Windows it terminates the process, so a shim would stop a running daemon.
  - **The daemon isn't detached.** `start_new_session` does nothing on Windows, so the shim's daemon may stop with it.
  - Until a fix lands, `mixcompanion serve` and `mixcompanion mcp` exit 1 on Windows with an error, and the daemon and shim tests skip there. `analyze`, the service, the validator and the in-process server tests still run on Windows.
  - The fix needs a liveness check that works on Windows (for example `OpenProcess` through `ctypes`, with no new dependency) and Windows creation flags for the detached daemon. It's due before F12, which ships a Windows installer, and before F7 if F7 is tested on Windows. The developer works on macOS.

- *Update, Dec 18, 2026:* Claude Code is the only client, so the daemon and shim on Windows are no longer due. `serve` and `mcp` keep refusing to start on Windows.

### F6b. Personal eval set and baseline

- *Added Dec 18, 2026:* the yardstick for F6c and F6d. It also replaces the core of F10's eval and is the listening step §6 Q19 waited for.
- **Goal:** judge the advice on real mixes, the developer's own, and keep a baseline to compare every later change against.
- **Touches:** A (a runner script), T, plus a local folder that's never committed
- **Done when:** `data/eval/` (ignored by git) holds 2–3 of the developer's mixes: exported stems, the master, a reference and a short brief (genre, intent, what's bothering you); a notes format records each piece of advice as agreed, noise or wrong, plus what was missing; a script re-runs the set and writes the reports beside the notes; and a baseline run of today's tool is stored, with a short summary in the feature's records. **Usable:** a repeatable way to tell whether a change made the advice better.

### F6c. Report fixes and missing measures

- *Added Dec 18, 2026:* fixes found when the generated faults were run through the F5 report.
- **Goal:** the precomputed report catches the common problems it now misses, and names the tracks behind each master finding.
- **Touches:** A, S, T
- **Done when:**
  - the reference delta no longer cancels a fault that raises loudness (compute it before the loudness match, or match on a mid band);
  - each master tonal finding names the tracks that own most of the energy in its region;
  - true peak, clipping count, loudness range and side/mid per region (with a mono check below about 150 Hz) are measured, with golden tests;
  - the transient rule no longer fires on sustained parts;
  - the fault suite gains the cases that slipped through (mud near 300 Hz across tracks, a narrow 3 kHz resonance, a part 8 dB too low, reverb wash, a bass boost under the kick), each caught or recorded as left to F6d;
  - the F6b set shows no regression against its baseline.

  **Usable:** the overview flags mud, harshness and clashes on the right track.

### F6d. Investigation toolkit

- *Added Dec 18, 2026:* builds ADR-008.
- **Goal:** the model measures what the question needs, on any track, range or section, and cites what it measured.
- **Touches:** A, S, T
- **Done when:**
  - offline mode stores each analysis as a capture folder (one WAV per track and the master, snapshot, timing, report), in the layout F8 will also write;
  - MCP tools cover, at least: band energy for any track, range and section; band ownership; a comparison of two tracks or a track and the reference; a narrowband resonance search; a masking probe that reports "possible" overlaps; and spectrum, overlay and spectrogram images;
  - every tool result carries a measurement ID and stays within a size budget;
  - the validator accepts measurement IDs as citations;
  - `advice_rules` is rewritten with investigation playbooks per problem type, and says what can't be measured (emotion, arrangement, intelligibility);
  - project notes (genre, intent, reference, the developer's taste) persist per project;
  - the capture layout and the library API are documented for Claude Code's Python escape hatch;
  - each tool has golden tests;
  - the F6b set beats its baseline.

  **Usable:** advice that names the track, the band and the reason.

### F7. Companion device: session snapshot

- *Update, Dec 18, 2026:* parked partway through Phase 5 on `murreyjs/f7-companion-session-snapshot` (snapshot 0.2.0, automatable Probe ID, the Phase 3 checks in Live, full snapshots from fake Live trees, and Phase 5's committed diff, probe map, observers and patches, with its review left). *Corrected Dec 19, 2026:* this note first said "after Phase 4". It resumes after F6d, with its plan as written, plus reading Live's locators so investigation tools can measure by section.

- **Goal:** the device reads the session and keeps the service's snapshot current.
- **Touches:** D, A (`session/`), S, T
- **Done when:** on load the device sends a full snapshot that validates against the schema, sends patches when tracks, devices or visible parameters change, maps each probe to its track, and passes its tests against fake LOM trees; in a Live test set with known devices the snapshot matches an expected file; and MCP `snapshot` returns it. **Usable:** the validator checks against your real set.

### F8. One-action listen from Live

- *Update, Dec 18, 2026:* `listen` writes a capture folder in F6d's layout, so the investigation tools work on live captures unchanged. The capture store needs a retention rule (§6 Q20).

- **Goal:** `listen` plays the chosen section once, captures it and returns a mix report.
- **Touches:** D (transport), A, T
- **Done when:** one MCP call sets the loop, plays one pass, stops, and returns a report with no manual export; the device refuses any command outside play / stop / set loop; and a report captured live matches the offline report on the same stems within tolerance. This is the PRD's original milestone-3 gate. **Usable:** the product loop, end to end.

### F9. Re-measure and deltas

- **Goal:** `remeasure` captures the same section again and reports what moved, finding by finding.
- **Touches:** A, S, T
- **Done when:** after a scripted change (in the fault suite: the fault removed; in Live: a known EQ cut on a test set), the delta report shows the target finding shrinking and unrelated findings staying within noise, matched by stable finding key rather than by report-local ID.

### F10. Advice quality harness, knowledge base, teach mode

- *Update, Dec 18, 2026:* partly replaced. F6b's personal eval set is the advice yardstick, and F6d's playbooks replace the knowledge base as the way to guide the model. A scripted harness over the fault suite may still come later, once the toolkit settles.

- **Goal:** measure advice quality without listening, and give the model device and technique notes.
- **Touches:** A (MCP resources and prompts), T (`advice-eval/`)
- **Done when:** an eval runs Claude over every fault-suite report with a goal and a snapshot, and records the validator pass rate, the share of suggestions that cite the injected fault's finding, and whether applying the suggestion (simulated in the fault suite) shrinks that finding; a baseline is stored; knowledge-base notes are served as MCP resources by device and problem type; and teach-mode explanations are a prompt variant covered by the same eval.

### F11. Probe feature mode

- *Update, Dec 18, 2026:* deferred indefinitely. On one machine, streaming raw audio over loopback is enough, and on-demand tools need the stored audio anyway.

- **Goal:** move per-track features into the probe so it streams numbers instead of audio.
- **Touches:** P, A, S, T
- **Done when:** each ported measurement matches its Python golden numbers within tolerance (the Python version is the spec), the analyzer accepts either mode per probe without other changes, and raw mode still works for prototyping.

### F12. Distribution hardening

- *Update, Dec 18, 2026:* deferred indefinitely. The product is a personal tool (ADR-005 update).

- **Goal:** something another person can install.
- **Touches:** all
- **Done when:** the probe is signed and notarized on macOS and signed on Windows, the Python service ships as a bundled runtime with an installer, the device is a frozen .amxd, the API-key-vs-backend question is decided, and a fresh machine goes from installer to a first report by following the README.

**Deferred:** the listening experiment and A/B preference logging (run them as soon as you can, and prune or re-weight F4–F5 measurements from the results), an in-Live chat panel, agent-applied changes (ADR-001), and the pedalboard lab (ADR-006c).

*Update, Dec 18, 2026:* the listening experiment is partly revived as F6b. Also deferred now: F11, F12, and parsing the `.als` file as a session source (ADR-004). Out of scope: separating the reference into stems (ADR-008).

## 4. Contracts to pin down first

All four are versioned (`schema_version`, semver). Additive changes are minor versions; anything else is a major version with a new folder.

### 4.1 Mix report (`schemas/mix-report`)

- **meta:** `report_id`, `schema_version`, `analyzer_version`, `created_at`, `measure_versions` (map of measurement → version + `status: placeholder|validated`), `snapshot_hash`, `section` (start/end in beats and seconds, tempo, sample rate), `capture` (mode, probes used, dropped-frame counts), `goal` (verbatim), `reference` (file and loudness-match gain, if any).
- **tracks[]:** `track_ref` (see 4.3), name, probe position, summary measures (integrated and short-term LUFS, peak, crest, band energies, width, correlation, transient stats). Mix bus is a track with `kind: master`.
- **findings[]:** `id` (short, report-local, what the LLM cites, e.g. `f3`), `key` (stable across re-measures, from type + tracks + band), `type` (enum: `loudness`, `crest`, `spectral_balance`, `transient`, `stereo`, `masking`, `reference_delta`, …), `tracks[]`, `band_hz?`, `measure`, `value`, `compare_to` (reference value, target or other track), `delta`, `unit`, `severity` (0–1), `measure_version`.
- **deltas?** (re-measure only): `previous_report_id`, and per finding key: before, after, change, `resolved | improved | unchanged | worse | new`.
- **Budget:** cap the finding count and keep per-track detail in a separate `get_report(detail=full)` call so the default report stays a few KB.

*Update, Dec 16, 2026 (F5):* the budget is 12 KB of compact JSON for 16 tracks plus master, with a reference and 12 findings. The default report keeps the top 12 findings and leaves `summary.band_energies` empty. Since mix report 0.3.0, `detail=full` carries each track's 31 band energies and ten region energies in `detail`, plus up to 50 findings with the same ids. Finding keys are `<type>:<measure>:<tracks>[:<region>]` ([contracts README](contracts/README.md#finding-keys)).

### 4.2 Probe → analyzer protocol (`schemas/probe-protocol`)

- **Transport:** local stream socket (see §6), length-prefixed frames, little-endian.
- **Handshake (JSON):** `protocol_version`, `probe_instance_id` (UUID made at instantiation and saved in plug-in state), plug-in version, OS / format / host name, sample rate, channel count, max block size, supported modes.
- **Control from the analyzer (JSON):** `arm` (mode `raw | features`, feature schema id), `disarm`, `ping`. Probes stream only while armed, so idle sets cost nothing.
- **Audio frame (binary):** magic, version, frame type, sequence number, `time_in_samples`, `ppq_position`, `is_playing`, tempo, frame count, channel count, then interleaved float32. One frame per host block, or batched.
- **Feature frame (binary, F11):** same header, then a fixed vector described by the feature schema id.
- **Health:** heartbeat, drop counter (ring buffer overflow), and sequence gaps, all surfaced in report `capture` meta.
- **Fixtures:** binary example frames in `schemas/probe-protocol/v0/fixtures`, decoded by C++ and Python tests.

*Update, Dec 3, 2026 (F2):* the frame fixtures are in `schemas/fixtures/{valid,invalid}/probe-protocol/v0/frame/`, next to every other contract's fixtures. Each `.bin` has a `.expected.json` sidecar with the expected decode, and `tools/gen_probe_fixtures.py` writes them. The byte layout is in [`schemas/probe-protocol/v0/PROTOCOL.md`](../schemas/probe-protocol/v0/PROTOCOL.md).

### 4.3 Device ↔ service messages (`schemas/device-protocol`, `schemas/snapshot`)

- **Transport:** WebSocket on localhost, JSON, every request with a `correlation_id`.
- **Device → service:** `hello` (device version, Live and Max versions), `snapshot` (full), `snapshot_patch` (RFC 6902 JSON Patch), `transport_state` (playing, loop start/length, song time), `probe_map` (probe instance id → track ref), `ack` / `error`, and `diagnostic` (an assumption check that failed, with its count; added in 0.2.0 by F7 Decision 15).
- **Service → device:** `request_snapshot`, `set_loop {start_beats, length_beats}`, `play`, `stop`, `status` (text for the device UI: "listening", "report ready"). Nothing else; the device rejects unknown commands.
- **Snapshot shape:** set (tempo, time signature, loop), `tracks[]` with `track_ref` (LOM id + index + name; LOM ids don't survive reloading the set), kind (`audio | midi | group | return | master`), group parent, output routing, sends, mixer (volume, pan, mute, solo), and `devices[]` (class name, display name, built-in or plug-in and format, chain index, `parameters[]` with name, value, display string, min, max, quantized flag).

### 4.4 MCP tools (`schemas/mcp`)

ADR-005 names `listen`, `snapshot` and `remeasure`; the rest fill gaps.

| Tool | Input | Output |
| --- | --- | --- |
| `snapshot` | `detail?` | session snapshot summary (or full) |
| `listen` | `section?` (bars or "current loop"), `tracks?`, `goal?` | mix report |
| `remeasure` | `report_id` | new mix report with `deltas` |
| `set_reference` | `path`, `section?` | reference summary (loudness, bands, crest, width) |
| `get_report` | `report_id`, `detail?` | report, optionally full per-track detail |
| `validate_suggestions` | `report_id`, `suggestions[]` of {`finding_ids[]`, `track`, `device`, `parameter?`, `change`, `rationale`} | per suggestion: accepted or rejected with reasons |
| `analyze_files` | `paths[]`, `snapshot_path?`, `goal?` | mix report (offline mode, F6) |

Also: **resources** for knowledge-base notes (by device and problem type) and a **prompt** carrying the advice rules (cite finding IDs, validate before presenting, show the goal-to-feature mapping you assumed).

*Update, Dec 18, 2026:* F6d adds investigation tools (ADR-008). The names are tentative and F6d fixes the schemas: `band_energy`, `band_ownership`, `compare`, `find_resonances`, `masking_probe` and `plot` (spectrum, overlay or spectrogram, returned as an MCP image). Each result has a measurement `id`, which `validate_suggestions` accepts beside finding IDs. The `advice_rules` prompt carries the investigation playbooks.

## 5. Testing each layer without listening

| Layer | How | Gate |
| --- | --- | --- |
| Contracts | Every language decodes every fixture; invalid fixtures are rejected; round-trip encode/decode is lossless | F2 onward, every PR |
| Probe | Catch2 on ring buffer and framing (including overflow and wrap); pluginval at a strict level; harness host plays a generated file with a scripted play head (loop wraps, tempo change, block-size change) and the received audio must equal the input **bit for bit** | Pass-through must be exact: compare output to input samples, not by ear |
| Capture alignment | Click or impulse on several tracks, cross-correlate captured windows | Offset within tolerance, at several buffer sizes and with latency-adding devices before the probe |
| Measurements | **Golden tests:** generated signals with known answers (sine at known level → LUFS and crest; pink noise → flat bands; synthetic drum hits with set attack → transient ratio; identical L/R → correlation 1, width 0; inverted R → −1). Loudness also against the EBU Tech 3341 / 3342 test signals if their license allows storing them. **Property tests:** gain invariance, time-shift invariance, channel-swap symmetry, silence handling | Within stated tolerance per measure |
| Relations + findings | **Synthetic-fault suite:** start from a clean generated mix (or a licensed stem set, locally), inject one fault per case, assert the matching finding is ranked top for its type. Cases: bass boost in the kick's band (masking), squashed kick transient (transient, crest), over-compressed bus (crest), too-narrow or polarity-flipped stereo (stereo), high-mid hump vs reference (reference delta), level 6 dB hot (loudness). Plus clean controls that must stay quiet | F5 onward, every PR |
| Validator | Table-driven: uncited, unknown ID, wrong track, device not present, out-of-range value, valid | 100% of cases |
| Companion device | TypeScript tests under Node against fake LOM trees: snapshot output validates, patches apply to give the new state, transport commands outside the allowlist are refused. In Live: a test set with known devices, compared to an expected snapshot file. **Mute the master or monitors**: nothing here needs sound | Snapshot equals expected |
| End to end | Harness host → probe → service → report, compared to the offline CLI on the same files. In Live: scripted `listen` on the test set, compared the same way | Within tolerance |
| Re-measure | Fault suite: report on the faulty mix, "apply the fix" in code, re-measure, assert the finding is resolved or improved and the others unchanged | F9 |
| Advice | `advice-eval`: Claude over fault-suite reports. Track validator pass rate, rate of citing the injected fault, and whether the simulated fix shrinks it. Compare to the stored baseline before merging prompt or schema changes | No regression vs baseline |

Listening, when it comes back, adds what none of these can tell you: whether a measurement matters to the ear. Every measurement carries `status: placeholder` until that happens.

*Update, Dec 18, 2026:* three changes to this table.

- **Investigation tools** (F6d) get golden tests like the measurements.
- **The fault suite** gains the cases F6c lists: mud across tracks, a narrow resonance, a buried part, reverb wash, and a bass boost under the kick.
- **Advice** is judged on F6b's personal eval set: the developer's own mixes and notes, re-run before merging a prompt, tool or rule change. The scripted `advice-eval` over fault-suite reports is optional (F10).

## 6. Open questions to resolve along the way

### Capture (resolve in F3)

1. **Probe-to-track identity.** A plug-in doesn't reliably learn its track. Candidate: the probe exposes its instance ID as a read-only parameter, and the companion device reads it through the Live API on each track's device chain. Check that Live exposes the parameter without Configure Mode, in VST3 and AU.

   **Update, Dec 13, 2026 (F3):** not resolved. The probe exposes a 20-bit tag of its UUID as a non-automatable "Probe ID" parameter, and the handshake carries the same `probe_tag`. Live 11 hides that parameter from the VST3 device panel and the Live API. `get parameters` returns only Device On. The planned fallbacks don't help, since every instance shows the same device name. The next option is to make Probe ID automatable, which F7 owns. The AU check is deferred to F12. Until then, captures identify probes by UUID and tag, and a duplicated probe gets a new UUID through `reassign_id`.

2. **Latency compensation.** Does the play-head position each probe sees line up across tracks when latency-adding devices sit before some probes? Measure with the impulse test before trusting masking.

   **Resolved (Dec 13, 2026, F3):** no. Live 11 doesn't move a probe's play head for latency before it on its track. A probe after a Compressor with 10 ms Lookahead was late by exactly 480 samples at 48 kHz and 441 at 44.1 kHz. Probes on plain tracks line up at +0.0. The fix is a per-probe offset: the sum of the Live API's `latency_in_samples` for the devices before the probe, which read 480 for that Compressor. F7's companion device supplies it. Until then, the capture CLI takes `--offset`.

3. **Pre-fader capture.** In Live, track devices sit before the mixer, so a probe hears post-chain, pre-fader audio. Should the analyzer apply fader and pan from the snapshot before measuring masking and relative levels? Automation makes this harder.

   *Update, Dec 16, 2026 (F5):* masking and the summed mix take an optional gain in dB per track, added to its energies before comparing. Offline, it's 0 dB. F8 sets it from the snapshot's fader. Pan isn't modeled, since masking pools channels. F8 decides whether pan becomes a per-channel gain, and how to handle automation.

4. **Probe transport.** Loopback TCP is simplest and cross-platform; Unix sockets and named pipes avoid the network stack; shared memory is fastest but the most work. Raw stereo float32 at 48 kHz is about 384 KB/s per track, so sockets are likely enough until a large set says otherwise.

   **Resolved (Dec 13, 2026, F3):** loopback TCP on `127.0.0.1`, port 47800 by default, with `TCP_NODELAY`. The analyzer listens and probes connect. In Live, 8 stereo probes at 48 kHz with a 128-sample buffer ran for 60 s with no drops or gaps. See [PROTOCOL.md](../schemas/probe-protocol/v0/PROTOCOL.md).

5. **Window and section length.** A minimum and maximum section, and how a section shorter than a bar or a tempo-automated section is handled.

   **Update, Dec 13, 2026 (F3 part):** F3 set the capture window rules below.

   - A capture covers only the song range every probe played, and captures shorter than 1 second are refused. There is no maximum yet.
   - Live 11's `time_in_samples` depends on tempo: it is the beat position converted at the current tempo, so it jumps at every tempo change. The receiver anchors each probe at its first block and places blocks end to end. It finds loop wraps from `ppq_position`.
   - Under tempo automation, capture positions are therefore counted samples, not Live's. Bar-based sections, sections shorter than a bar, and mapping bars to samples under tempo changes are left to F8.

### Service and MCP

6. **Process model.** The service has to be long-running (probes and the device connect to it), but Claude Desktop starts local MCP servers over stdio. Options: a daemon with streamable HTTP plus a thin stdio shim for Desktop, or let Desktop launch the daemon. Check what Claude Desktop and Claude Code currently support.

   **Resolved (Dec 15, 2026, F6):** a daemon with streamable HTTP plus a thin stdio shim. `mixcompanion serve` runs on `127.0.0.1:47801` and records its port in `~/.mixcompanion/daemon.json`. Claude Desktop runs local servers only as stdio processes, and its custom connectors are connected from Anthropic's cloud, so they can't reach localhost. It launches `mixcompanion mcp`, which finds the daemon or starts it detached, and forwards requests through the MCP SDK's client. The daemon outlives each chat, so it can later hold probe (F3) and device (F7) connections. Claude Code takes either the HTTP URL or the shim. Not chosen: a stdio-only server, which would die with each chat, and letting Desktop launch the daemon, since two clients would each start one. See [mcp.md](mcp.md).

7. **Validator enforcement.** In Claude Desktop the model can write advice without calling `validate_suggestions`. v1 enforcement is cooperative (prompt plus tool). Hard enforcement needs your own client or UI; decide whether showing validated suggestions on the device itself is worth doing earlier.

   **Update, Dec 16, 2026 (F6):** in F6's one advice conversation (Claude Code, through the shim, over a fixture report), the model validated every suggestion before showing it, showed only accepted ones and reported the `range_unchecked` note, from the `advice_rules` prompt alone. One conversation isn't a measure of how reliably it does so: that's F10's harness. A gap showed up: no tool shows the model the snapshot's device and parameter names, so it read the fixture file from the repo. F7's `snapshot` tool should also serve a stored report's snapshot, so offline mode doesn't depend on the model guessing names.

   *Update, Dec 18, 2026:* F6d's validator accepts measurement IDs from the investigation tools as citations (ADR-002, amended). Enforcement stays cooperative. Claude Code is the only client.

8. **Goal-to-feature mapping.** Does the model propose the mapping in chat only, or does it go into the report request (`goal_targets`) so re-measure can score against it?

   **Resolved (Dec 15, 2026, F6):** both. The model proposes the mapping in chat, and the `advice_rules` prompt asks it to send what the user agreed to as `goal_targets` in `analyze_files` (and later `listen`). Each target is `{measure, track?, band_hz?, direction, target_value?, unit?, note?}`, with `direction` one of `increase`, `decrease`, `match_reference` or `target`. The report stores them in `meta.goal_targets` (mix report 0.4.0). F6 stores and shows them but doesn't score against them: F9 and F10 do.

9. **Reference input.** File path only, or also a probed reference track in Live? How loudness matching is done before the delta.

   *Update, Dec 16, 2026 (F5):* a file path only (`--reference`, and F6's `set_reference`). A probed reference track waits for F8. The reference is measured at its own sample rate and length. The loudness-match gain is mix integrated loudness minus reference integrated loudness. The tonal delta per octave region adds that gain to the reference. Loudness, crest and width compare raw values. See [findings.md § Reference](findings.md#reference).

   **Update, Dec 16, 2026 (F6):** `set_reference` makes a reference file the session's, so every later `analyze_files` report compares the mix to it and records it in `meta.reference`. It can measure a `section` of the file in seconds. Its loudness-match gain is against the latest report's mix, F5's master or summed tracks, so it equals the gain the next report on the same files records. With no report yet, the gain is 0 and the tool says the match is pending. Each report's stored inputs keep the reference path and section, for F9's `remeasure`.

10. **Masking model.** The placeholder will be band-energy overlap over time. A partial-loudness or excitation-pattern model is the likely upgrade; choose once listening is possible.

    *Update, Dec 16, 2026 (F5):* the placeholder is in [findings.md § Masking](findings.md#masking): per pair and octave region, the share of 100 ms blocks where both tracks are active and within ±6 dB of each other. It doesn't pass the fault suite. At a 6 dB bass boost the bass sits about 8 dB under the kick's peaks, the same relation the clean mix's Pad has to the Keys' onsets, so the two score alike. No denominator, window or floor tried separated them. The masking cases are strict xfails, and masking is off in reports (F5 Phase 9). F5b owns the fix (§3). Still open: a model that tells a sparse track under a sustained one from two sustained parts at similar levels, a cleaner generated mix (for its own reasons), or both.

    *Update, Dec 18, 2026:* masking moves to an on-demand tool in F6d that reports "possible" overlaps for the model to weigh, not a ranked finding. A better model can still replace it later.

### Session

11. **Live version floor.** The PRD says Live 11; the ADRs cite Live 12 docs. Live 11 means Max 8 and the older `[js]` object (ES5); Live 12 brings Max 9 and `[v8]`. Pick a floor before writing device code.

    **Resolved (Dec 1, 2026):** Live 11 Suite with its bundled Max 8 and `[js]`. See [ADR-007](ADR.md#adr-007-live-version-floor-for-v1).

12. **Snapshot cost.** How long a full read takes on a large set, and which parameters to observe live vs re-read on demand.

13. **Parameter ranges for plug-ins.** Live gives min and max for exposed parameters, often as 0–1. Decide when the validator can check a value and when it should skip the check and say so.

    **Resolved (Dec 15, 2026, F6):** the validator checks a range only when the value's unit is known to match the parameter's `min` and `max`:

    - **Raw values.** `value.unit` is `raw`, the scale of the snapshot's `value`, `min` and `max`.
    - **Built-in devices.** The parameter's `display` ends in the value's unit and shows the same number as its raw `value`, within the display's rounding. EQ Eight's gain (`0.0 dB`, value 0) passes. The mixer's volume (`-4.1 dB`, value 0.7) doesn't.
    - **Changes and steps.** A relative change is checked as the current value plus the change. A quantized parameter must land on a whole step.

    Plug-in parameters are often 0 to 1 whatever they control (ADR-004), so they're checked only in raw units. Otherwise the suggestion gets a `range_unchecked` note and the model is told to say so. See [mcp.md § The range rule](mcp.md#the-range-rule).

### Distribution and licenses

14. **JUCE license tier** for shipping (free tier limits vs commercial vs AGPL), and whether that changes the probe's license.
15. **Python runtime bundling** (PyInstaller, Briefcase, or an embedded interpreter), and whether the size or startup time pushes measurements native sooner (ADR-005's trigger).
16. **API key vs backend:** users bring a Claude API key, or go through a backend you run. (In v1 they bring Claude Desktop or Claude Code.)
17. **Signing:** Apple developer account and notarization for the probe and service; a Windows signing certificate.
18. **Test data and knowledge base licenses.** Fault-suite base material (generated vs licensed stems) and whether Ableton's device documentation can be quoted in knowledge-base notes.
19. **When to listen.** Set a trigger for running the postponed experiment, and plan which F4–F5 measurements it can promote from placeholder to validated or remove.

    *Update, Dec 13, 2026 (F4):* the five F4 placeholders (crest factor and level, loudness, band energies, transients, stereo) are defined in [measurements.md](measurements.md), with each module docstring in `analyzer/src/mixcompanion/measures/` as the detailed spec. Transient strength and stereo width follow no standard, so they are the likeliest to change after listening. Promoting a measurement changes its `status` in `meta.measure_versions` to `validated`. Changing its definition bumps its version.

    *Update, Dec 18, 2026:* F6b is the listening step for now: the developer judges advice on their own mixes by ear. A measurement is promoted to `validated` only by a deliberate decision recorded in that feature.

### Investigation (added Dec 18, 2026)

20. **Capture retention.** A capture of 16 stereo tracks over 30 s is roughly 180 MB as float32 WAV. Decide what to keep (the last N, or pinned captures), and whether to store 24-bit to halve the size. F6d sets a default and F8 applies it.
21. **Tool result budget.** The default size of each investigation result, how many plots fit a conversation, and when a tool returns a summary instead of a series. F6d sets it.
22. **Promoting Python analyses.** When the model's own Python in Claude Code becomes a tool: for example, after the same analysis appears in two or more eval conversations, or when a citation needs it. F6d sets the rule.

## 7. Where the PRD no longer matches the ADRs

The PRD isn't changed here; these are the places to update when you choose to.

*Update, Dec 1, 2026:* the PRD now carries a dated "Superseded" note at each of these places, and its original text is kept.

### Milestones section

- **Milestone 1 (experiment)** is now postponed, and the intro paragraph ("the first step is a cheap experiment") no longer holds. Building now starts at F1.
- **Milestone 2** says to formalize "only the measurements that proved useful". The plan now builds the full PRD measurement set as placeholders.
- **Milestone 3** describes a "Max for Live capture device per track". ADR-003 replaced that with native JUCE probes, and ADR-004 puts session reads in one companion device on the master track. It also has no MCP step.
- **Milestone 4** promises a "master-track device with goal input and chat panel" and "advice shows up inside Live". ADR-005 says v1 chat runs in Claude Desktop or Claude Code over MCP, with no in-Live panel.
- **Milestone 5** includes A/B preference logging, which needs listening and is now deferred, and an "apply" button through the Live Object Model, which ADR-001 defers until advice quality is proven.
- No milestone covers the probe's feature mode, contract versioning, golden tests or distribution, which ADR-005's "shippable later" goal now asks for.

*Update, Dec 18, 2026:* milestone 1's experiment is partly revived as F6b, on the developer's own mixes. Exported stems are F6b–F6d test material only, so ADR-003's "stems aren't the main flow" still stands.

### Elsewhere in the PRD

- **Components table:** "Session bridge: AbletonOSC remote script" is the alternative ADR-004 rejected. "Audio capture: Max for Live device per track" is superseded by ADR-003. "LLM advisor: hosted model" is now Claude Desktop / Claude Code through MCP in v1.
- **How it works, step 1** gets audio "by rendering stems or from the recorded clip files"; ADR-003 rejects exported stems as the main flow in favor of real-time probes.
- **Non-goals:** "v1 analyzes rendered or recorded audio" conflicts with real-time capture during loop playback (analysis still runs after capture, so the intent survives; the wording doesn't).
- **Risks table:** "Live version differences … pin to Live 11 (AbletonOSC)" conflicts with ADR-004's choice of the Max for Live API and with ADR-006b's Live 12 references (open question 11).
- **Open questions:** the first one (analyzer in Max for Live vs external Python) is answered by ADR-005; the second (local vs hosted LLM) is mostly answered by running in Claude Desktop / Claude Code.
- **Check step:** the PRD's validator also rejects "parameter value outside the device's range"; ADR-002 lists only uncited suggestions and devices not on the track. This guide keeps the range check where the range is known (open question 13).
- **Knowledge base** is a PRD component with no ADR; here it becomes MCP resources in F10.

The ADR doc has one stale line too: its decision log says the proposed ADRs wait "until the drum-session experiment confirms which measurements are worth building", which no longer gates anything.

*Resolved, Dec 1, 2026:* the ADR decision log now marks ADR-001 to ADR-005 accepted, and keeps the old line as a superseded note.
