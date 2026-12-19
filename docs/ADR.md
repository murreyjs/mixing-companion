# Mixing Companion: Architecture Decision Records

Nov 26, 2026 · @Joe

The companion lives inside Ableton Live, listens to the tracks you point it at, reads the session read-only, and answers prose goals with specific, measurement-backed advice. It never changes your set. Requirements live in the [PRD](PRD.md); this doc records why the architecture looks the way it does.

## Decision log

ADR-001 to ADR-005, ADR-007 and ADR-008 are accepted, and the [Implementation Guide](IMPLEMENTATION.md) builds on them. ADR-006a and ADR-006b are rejected; ADR-006c is deferred.

*Update, Dec 18, 2026:* ADR-002 is amended and ADR-008 is added. The product is now a personal tool used from Claude Code, and the effort moves from infrastructure to advice quality (Implementation Guide §3).

*Superseded, Nov 27, 2026:* this log used to say "ADR-002 is accepted. The rest are proposed until the drum-session experiment confirms which measurements are worth building." The experiment is postponed (see the Implementation Guide), so it no longer gates these decisions.

| ID | Decision | Status |
| --- | --- | --- |
| ADR-001 | Advisory only: read the session, never write to it | Accepted |
| ADR-002 | Measure, then reason: every suggestion cites a finding or a measurement (amended Dec 18, 2026) | Accepted |
| ADR-003 | Capture audio with native JUCE probe plug-ins on each measured track | Accepted |
| ADR-004 | Read session state through one Max for Live companion device (Suite required) | Accepted |
| ADR-005 | Analyzer is a separate Python service: audio window in, mix report out | Accepted |
| ADR-006a | Custom plug-in host or DAW | Rejected |
| ADR-006b | Ableton Extensions SDK | Rejected |
| ADR-006c | Headless offline lab (pedalboard) | Deferred |
| ADR-007 | Live version floor for v1: Live 11 Suite with its bundled Max 8, `[js]` | Accepted |
| ADR-008 | Claude investigates on demand: a precomputed overview plus measurement tools over stored captures | Accepted |

## ADR-001: Advisory only

**Decision:** the companion reads the session and listens, but never writes device parameters, routing or clips. Starting and stopping playback and setting the loop brace are allowed, since they change nothing in the set.

**Context:** an agent that applies changes needs an experiment loop (apply, play, re-measure, keep or revert), its own change log because Live's undo stack mixes with your edits, conflict handling when you touch a knob, and exact parameter ranges for every plug-in. Each experiment also costs real-time playback: 8 bars at 90 BPM is about 21 seconds plus settle time.

### Alternatives considered

- Full agent that applies and verifies changes: most capable, roughly twice the system, and the real-time clock limits it to 2 to 3 experiments a minute.
- Advisory with an "apply" button per suggestion: deferred until advice quality is proven.

### Consequences

- One listen per question, so response time is one loop pass plus model latency.
- You verify the advice. The re-measure action (listen again, report the delta) is how a suggestion is confirmed or refuted.
- Advice quality is the whole product; nothing else can hide a generic answer.
- Revisit when: re-measure logs show most suggestions move the target finding, and applying them by hand is the bottleneck.

## ADR-002: Measure, then reason

**Decision:** a deterministic DSP layer turns audio into a mix report of numbered findings. The LLM sees only that report, the session snapshot and your goal, never raw audio. Every suggestion must cite a finding ID, and a validator rejects any that cite none or name a device that isn't on the track.

*Note, Dec 1, 2026:* the validator also rejects parameter values outside the device's range where that range is known (the PRD's check step; Implementation Guide F6 and open question 13).

*Amended, Dec 18, 2026:* a suggestion cites a finding ID **or a measurement ID**. Beside the report, the LLM can call measurement tools on the stored capture (ADR-008), and each result carries an ID the validator accepts like a finding's. Derived plots (spectra, spectrograms, overlays against the reference) count as measurements, so the LLM may see them. Raw audio is still never sent. The device, parameter and range checks are unchanged.

- **Why:** run on generated faults, the F5 report missed mud, a narrow resonance, a buried part, reverb wash and a bass/kick clash. Citing findings only then kept the model to the weak signals that did fire. The analyzer decided the ceiling, as the Consequences below predicted.
- **What stays:** advice must still rest on something measured and checkable. The model can raise a problem only after measuring it.

**Context:** "saturate the drums and cut the bass at 400" is what any forum says. Advice is only worth having if it is specific to this mix ("drum bus crest factor is 14 dB vs 9 dB on the reference") and checkable afterwards.

### Alternatives considered

- Send audio to an audio-capable model: unverifiable, and its "hearing" can't be unit-tested.

  *Update, Dec 18, 2026:* still rejected. Claude takes no audio input. Late-2026 studies found audio models at or near chance on mix judgments: telling muddy from thin or over- from under-compressed vocals ([MixJudge](https://arxiv.org/abs/2610.30783)), and noticing which changes matter ([MusicListenBench](https://arxiv.org/abs/2611.29375)). Prompting them to listen and revise often made mixes worse ([MixAgent](https://arxiv.org/abs/2610.29093)). These are preprints, not yet reviewed.

- Text-audio embeddings (CLAP) to score "punchy": a possible secondary signal later, too noisy to ground advice on.

### Consequences

- Everything left of the mix report is testable with synthetic faults (squash a kick transient, boost bass at 400 Hz, check it's flagged).
- The model can't invent a problem it has no measurement for, but it can miss problems the analyzer doesn't measure. The measurement set decides the ceiling.
- Prose goals need a mapping to features ("punchy" to crest factor and transient strength). The model proposes the target and shows it; you can correct it.

## ADR-003: Audio capture through native JUCE probes

**Decision:** a small native probe plug-in, built with JUCE as VST3 (and AU on Mac), sits on each track you want measured (drum bus, kick, bass, master). It passes audio through untouched and copies it into a ring buffer, which it streams to the analyzer while the loop plays. It doesn't read session state; the companion device does that for the whole set (ADR-004).

**Context:** the Live API exposes session state but not track audio, so something has to sit in each signal path. A probe does almost no work, so the cleanest version is native code with nothing between it and Live's audio thread.

### Alternatives considered

| Option | For | Against |
| --- | --- | --- |
| JUCE probe (chosen) | Industry standard for plug-ins; mature VST3 and AU support; lowest CPU; works in any DAW | Mac and Windows builds; code signing and notarization; a second ecosystem beside Max |
| nih-plug (Rust) probe | Memory-safe, light | Smaller ecosystem; no AU; no advantage for a probe this simple |
| Max for Live probe (`plugin~`) | Same ecosystem as the companion device; no native build | Max audio overhead on every probed track |
| Exported or rendered stems | No code in Live | Manual export each time; rejected as the main flow |

### Consequences

- Measurement is real time, so a listen takes one pass of the loop.
- Captured audio is post-chain at the probe's position, so placement (pre- or post-fader) matters. The probe should report its position.
- Each probe stamps its windows with the host's song position, so masking between tracks compares the same window.
- Probes stream to the analyzer over shared memory or a local socket, not through the companion device.
- Check JUCE's license tiers before distributing it.

## ADR-004: Session state through a Max for Live companion device

**Decision:** one Max for Live device on the master track reads the whole session through the Live API: tracks, groups, sends, routing, device chains and visible parameter values. It reads only, plus three transport calls: play, stop and set loop. Live Suite (or the Max for Live add-on) is required.

**Context:** the Max for Live Live API is documented and supported by Ableton and Cycling '74 and tracks each Live release. The Remote Script Python API works but is unsupported and has broken between Live versions. Restricting the product to Suite owners is acceptable.

### Alternatives considered

- Read-only Remote Script (AbletonOSC fork): fast bulk reads and works on Standard, but unsupported, needs a manual install, and takes a control-surface slot.
- Extensions SDK: see ADR-006b.
- Parse the saved `.als` file (gzipped XML), added Dec 18, 2026: it needs no Max and no Live running, and built-in devices store readable parameter values. It wasn't weighed when this ADR was written. Not chosen as the main source, because it shows only the last save, third-party plug-ins often store opaque state, and it can't do what the device also does: run the transport, map probes to tracks, supply latency offsets and keep the snapshot current. It stays a possible offline fallback.

### Consequences

- Install is one .amxd dropped on the master track, saved with the set.
- Live API calls run on Max's low-priority thread, so reading every parameter in a large set is slow. Take one snapshot when the device loads, then keep it current with observers.
- Third-party plug-ins show only their exposed parameters. Live auto-exposes up to 64; beyond that you choose them in Configure Mode, and no API can do it for you. Advice then names the plug-in and the move without quoting its current value.
- VST2 parameters often arrive as bare 0 to 1 values. Use the display string Live provides where it exists.
- The device is the natural home for an in-Live chat panel later (ADR-005).
- Because it never writes, it can't damage a set.

## ADR-005: Analyzer as a separate Python service

**Decision:** a local Python service (numpy, scipy, librosa, pyloudnorm) owns all measurement behind one contract: audio windows plus a session snapshot in, a versioned mix-report JSON out. The same service exposes MCP tools (`listen`, `snapshot`, `remeasure`), so in v1 the chat runs in Claude Desktop or Claude Code rather than a custom UI.

**Context:** the probes and companion device should stay thin, because native and in-Live code is the slowest to iterate on. Python has the best audio-analysis libraries, and your drum-session experiment scripts can become the service directly. Speed isn't the constraint here: the analyzer runs once per question on a capture of about 20 seconds, and numpy and scipy are compiled underneath. Iteration speed is, because the measurement set will keep changing until the experiment settles it.

*Note, Nov 27, 2026:* the drum-session experiment is postponed, so there are no experiment scripts to promote; the service is built from scratch starting at F1 (see the [Implementation Guide](IMPLEMENTATION.md) §3). The iteration-speed argument still holds: every measurement stays a placeholder until the listening experiment runs.

### Alternatives considered

- Analysis inside the probe (C++/JUCE, matching ADR-003): fastest and required for live metering, but every new measurement means a native rebuild.
- A separate orchestrator process in front of the analyzer: only worth it once there is real orchestration (applying changes, experiments, a custom UI). In an advisory v1 the only steps are listen, analyze, reason. Its language would be chosen then, on its own merits.

### Consequences

- Probes, companion device and analyzer can each be tested alone; the analyzer gets the synthetic fault suite.
- The mix-report schema is the stable boundary. Version it, keep findings small (ID, track, band, measure, value, delta).
- No in-Live chat panel in v1. Revisit when the advice is good enough that switching windows is the main annoyance.

**When to move measurements native:** when you want live metering while playing, or when packaging for distribution makes a bundled Python runtime the weak point.

- Moves into the JUCE probe: per-track, per-buffer features. Peak, RMS and crest factor; momentary and short-term loudness; about 30 band energies; transient strength; stereo correlation and width.
- Stays central: anything that compares tracks or spans the section. Masking (computed from the probes' time-aligned band energies), reference comparison, integrated loudness, ranking findings, building the mix report.
- The probe keeps its raw-audio mode, so new measurements are prototyped in Python before earning a native version.

**Goal: shippable later.** The aim is to ship this to other people once the measurements are tuned. Until then, these habits keep a port mechanical:

- Golden tests for every measurement: stored test audio plus expected numbers. A native port is done when it matches within tolerance, so the Python version is the spec.
- Language-neutral contracts: the mix-report schema and the probe-to-analyzer protocol stay versioned plain data. Nothing only Python can read crosses a boundary.
- One probe protocol with two modes, raw audio and feature streams, so moving a measurement into the probe changes no other piece.
- Licenses checked early: JUCE's tier, each Python library, and any test dataset (several in the PRD are non-commercial only).
- Open: whether users bring their own Claude API key or go through a backend you run.

*Update, Dec 18, 2026:* shipping to others is deprioritized. The product is a personal tool, and Claude Code is the only v1 client. These habits still hold, since they cost little, but the native port (F11) and distribution (F12) are deferred indefinitely. The MCP service also gains an investigation layer: measurement tools over stored captures (ADR-008).

## ADR-006: Options set aside

**006a. Custom plug-in host or DAW: rejected.** Hosting the plug-ins yourself gives faster-than-real-time rendering and every parameter with units. But it moves the work outside your session, narrows it to a stereo mastering chain (a crowded market and a PRD non-goal), and means owning plug-in crashes, iLok licensing and latency compensation.

**006b. Ableton Extensions SDK: rejected for now.** It's TypeScript on Node and it requires Live Suite 12.4.5 beta. It has no access to live audio buffers and can't start or stop playback. Its render call renders pre-FX, so it can't hear your device chain. Revisit when it leaves beta and if you move to Live 12 Suite.

*Note, Dec 1, 2026:* the project stays on Live 11 for now (ADR-007). This stays rejected unless that changes. Even on Live 12 it wouldn't replace the probes or the companion device, for the reasons above.

**006c. Headless offline lab (pedalboard): deferred.** Export a loop, load the same plug-in in Spotify's `pedalboard`, and search settings faster than real time against a measured target. This only matters once the companion applies changes (ADR-001), so it's parked with that decision.

## ADR-007: Live version floor for v1

Dec 1, 2026.

**Decision:** v1 targets one setup: Live 11 Suite with the Max 8 it bundles. The companion device's Live API code runs in `[js]` (ES5), and its networking runs in Node for Max. The device's TypeScript compiles to ES5 for `[js]`. Moving to `[v8]` later is a recompile, not a rewrite.

**Context:** v1 is a personal release for your own setup, which is Live 11 Suite. An upgrade to Live 12 isn't planned, but it's still possible before device code starts. By default Live 11 runs Max for Live devices in its bundled Max 8, which has only `[js]`. `[v8]` needs Max 9, and whether Live 11 can run devices in Max 9 is unverified. Only the companion device is affected; the probes (ADR-003) and the analyzer (ADR-005) don't depend on the Live or Max version.

### Alternatives considered

- Live 12 with Max 9 and `[v8]`: modern JS and tests that match the runtime, but needs a paid upgrade.
- Live 11 pointed at a separate Max 9 install, with `[v8]`: modern JS on the current setup if it works, but unverified and an unusual configuration.
- Two build targets (`[js]` and `[v8]`): widest reach, but doubles device builds and tests for users v1 doesn't have.

### Consequences

- `[js]` is ES5 only. TypeScript features that need newer runtime support (`Map`, `Set`, `Promise`, `async`) need polyfills or are avoided. Node tests run modern JS, so CI also checks that the compiled `[js]` output is ES5.
- Node for Max code runs on the Node version Max 8 bundles. Check it before choosing a WebSocket client.
- Other users are out of scope for v1. Max 9 still ships `[js]`, so the device should also load in Live 12 if you upgrade, but that's untested.
- Revisit before F7, when device code starts, so a later switch never means rewriting ES5 code. Switch to `[v8]` if by then you've upgraded to Live 12, or if Live 11 turns out to run devices in a separately installed Max 9. Revisit again before distribution (F12).

*Update, Dec 2, 2026 (F1):* two findings for the F7 revisit.

- **TypeScript is pinned to 5.9.** TypeScript 6.0 deprecates `target: ES5` and 7.0 removes it, and typescript-eslint supports only TypeScript below 6.1. Staying on `[js]` means either keeping the pin or using TypeScript for type checks only, with Babel or SWC producing ES5. Moving to `[v8]` removes the constraint.
- **Node for Max in Live 11 is Node 16.6.** Live 11 bundles Max 8.5, whose Node for Max runs Node 16.6 (Max 8.6 moved to Node 20.6, but ships with Live 12). Node 16 and its OpenSSL 1.1.1 have been out of support since September 2023, and Cycling '74 doesn't plan to update Max 8.5. F8's WebSocket client must run on Node 16. Sources are in `companion/README.md`.

*Update, Dec 14, 2026 (F7 revisit):* stay on `[js]` and keep the TypeScript 5.9 pin.

- **Still Live 11.** F3's Live checks ran in Live 11.3, and running Live 11 devices in a separate Max 9 is still unverified, so neither switch condition above holds. `companion/src/lom/` stays ES5.
- **The 5.9 pin still works.** tsc's ES5 output goes through rollup, typescript-eslint supports 5.9, and `es-check` guards the bundle. Babel or SWC would add a second compiler for a problem that hasn't happened yet.
- **The WebSocket link moved to F7** and runs on Node 16.6: `ws` 8 and `ajv` 8, bundled by rollup into one file so the device needs no `npm install` in Max.
- **Revisit at F12**, or sooner if a TypeScript or typescript-eslint update the project needs drops 5.9, or if you move to Live 12. Recorded in F7 goals.md Decision 1.

## ADR-008: Claude investigates on demand

Dec 18, 2026.

**Decision:** the analyzer serves three layers. (1) Every capture is stored as a folder: one WAV per track and the master, the snapshot, timing and the report. (2) A precomputed report gives an overview of what's worth looking at. (3) Typed MCP tools let the model measure the stored capture on demand: any track, frequency range or section, comparisons between tracks and against the reference, and plots. Each tool result carries a measurement ID the model can cite (ADR-002). In Claude Code, the model may also run its own Python on the capture folder with the analyzer as a library. An analysis it keeps writing gets promoted into a tool.

**Context:** a friend dropped stems, a master, screenshots of the device chains and a reference into claude.ai and got valuable advice. That Claude couldn't hear either: it ran its own Python on the files and chose what to measure for the question asked. The F6 design gives the model one fixed report instead, and the fixed report misses the problems an engineer hears first (ADR-002's amendment). Letting the model choose what to measure is what made the browser flow useful, and it can be automated on top of the probes and device.

### Alternatives considered

- Fixed report only (the F6 design): deterministic and easy to test, but it limits the advice to what the rules anticipated.
- Python only, as in the browser: the most flexible, but results are hard to cite or test, and raw output can flood the context.
- An audio-capable model: see ADR-002. Studies find them near chance on these judgments.
- Separating the reference into stems (Demucs) for stem-to-stem comparison: a heavy model for a marginal gain. Band ownership over your own stems answers most "which track" questions.

### Consequences

- Each tool is deterministic and gets golden tests. Advice quality moves to a personal eval set of the developer's own mixes, kept locally (Implementation Guide F6b).
- The model's path through a question varies. Investigation playbooks in the `advice_rules` prompt steer it, for example "muddy": band ownership in 150–500 Hz, then the overlap between those tracks, then the top contributor's EQ.
- Tool results need a size budget, so a few calls don't crowd the context. A plot costs about a thousand tokens.
- Captures take disk space, roughly 180 MB for 16 stereo tracks over 30 s, so the store needs a retention rule.
- The validator accepts measurement IDs. It still checks every device, parameter and range a suggestion names.

## Sources

- [Ableton Extensions SDK beta](https://cdm.link/ableton-extensions-beta/) (CDM)
- [Extensions SDK limitations](https://www.kvraudio.com/forum/viewtopic.php?p=9250654) (KVR forum review of the SDK docs)
- [Saving plug-in parameter configurations](https://help.ableton.com/hc/en-us/articles/209073089) (Ableton Help: 64-parameter auto-configure)
- [Feature request: programmatic Configure API](https://forum.ableton.com/viewtopic.php?p=1837238) (Ableton forum)
- [LivePilot](https://raw.githubusercontent.com/dreamrec/LivePilot/HEAD/README.md) (Remote Script and Live Object Model threading)
- [AI Mixing Companion: PRD and Architecture](PRD.md)
- [MixJudge](https://arxiv.org/abs/2610.30783), [MusicListenBench](https://arxiv.org/abs/2611.29375), [MixAgent](https://arxiv.org/abs/2610.29093) (2026 preprints on audio models and mix judgments)
- [De Man & Reiss, AES 138 (2015)](https://joshreiss.github.io/documents/2015/DeMan%20Reiss%20-%20AES138.pdf) (which features predict mix preference)
- [Hafezi & Reiss, JAES (2015)](https://www.aes.org/e-lib/browse.cfm?elib=17637) (objective masking measures fit multitrack music poorly)
- [LOM - The Live Object Model](https://docs.cycling74.com/api/latest/max8/vignettes/live_object_model) (Cycling '74, documents Live 12.3.5)
