# F7 Phase 3 Spike

A throwaway Max for Live patch for the F7 Phase 3 checks in Live 11 (`kb/feature/murreyjs/f7-companion-session-snapshot/plan.md`). It isn't part of the companion device, and only its findings are kept, in that feature's `phase-3-results.md`.

## Files

- `spike.js`: ES5 `[js]` with one message per check.
- `spike-node.js`: `[node.script]` that echoes `echo` strings back and appends `log` lines to `out/spike.log`.
- Ignored by git: `spike.amxd`, `out/` and the copied `companion.js`.

## Setup

1. Install the probe: copy `probe/build/MCProbe_artefacts/Release/VST3/MC Probe.vst3` into `~/Library/Audio/Plug-Ins/VST3/`, rescan plug-ins in Live, and use fresh probe instances.
2. Build `companion/` (`npm run build`), then copy `companion/dist/lom/companion.js` into this folder.
3. In Live, drop a Max Audio Effect on the master track, open it in Max, and save it here as `spike.amxd`. Saving first puts this folder on Max's search path.
4. Add an object `[js spike.js]`, then send it `build` from a message box. That creates a message box for each check, `[node.script spike-node.js @autostart 1]` wired both ways, and `[js companion.js]`.
5. Click `reset_log`. `out/spike.log` should start with `log reset; node v16…`.

## Messages

| Message | Check | What it logs |
| --- | --- | --- |
| `identity` | 1 | Each device with a "Probe ID" parameter: value, min, max, `is_quantized`, `str_for_value` and the decoded tag |
| `latency` | 2 | `latency_in_samples` of every device, into rack chains, and the upstream sum on each track |
| `latency_observe`, `latency_stop` | 2 | A line for each `latency_in_samples` change |
| `formats` | 3 | `class_name`, `class_display_name` and `info` of every plug-in device |
| `routing` | 4 | Kind fields, output routing, volume, pan, sends, and mute and solo on every track, the returns and the master |
| `env` | 5 | `JSON`, `Task` and `LiveAPI`, and the Max and Live versions |
| `sizes` | 6 | 10 KB, 100 KB and 1 MB JSON strings through `[node.script]` and back: intact or not, and timings |
| `soak N KB` | 6 | N round trips of KB kilobytes |
| `walk` | 7 | Time to read every parameter's name, value, min, max, `is_quantized` and `str_for_value` |
| `observe_all`, `observe_report`, `observe_stop` | 7 | A value observer on every parameter: count, registration time and callbacks per second |
| `reset_log` | none | Clears `out/spike.log` |
