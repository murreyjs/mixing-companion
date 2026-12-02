# AI Mixing Companion: PRD and Architecture

Nov 24, 2026 · @Joe

*Parts of this PRD are superseded by the [ADRs](ADR.md) and the [Implementation Guide](IMPLEMENTATION.md); see [IMPLEMENTATION.md §7](IMPLEMENTATION.md#7-where-the-prd-no-longer-matches-the-adrs). Each superseded part carries a dated note, and the original text is kept.*

## Summary

The AI Mixing Companion sits beside an Ableton Live session. It measures what the audio is actually doing, reads which devices and settings are on each track, and tells you what to change to get the sound you're after, with the measurements behind each suggestion. It advises; it doesn't mix for you.

The core principle is **measure, then reason.** A deterministic DSP layer turns audio into numbers: loudness, spectral balance, frequency masking between tracks, transients, stereo image. The LLM only reasons over those numbers and the session state. It never "listens" to raw audio, so every suggestion can point to a measurement you can check.

**Market reality:** several open-source projects already connect LLMs to Ableton through MCP, but they focus on *controlling* Live (creating clips, setting parameters). None is built around measurement-grounded mixing feedback. That gap is this product.

## Problem and users

Getting better at mixing is slow because feedback is slow. You only find out a mix is muddy or the drums lack punch by comparing it against references on several systems, or by asking someone more experienced. Meters show numbers, but they don't say which number matters for *this* goal on *this* track, or which knob to turn.

| User | What they want | What they use today |
| --- | --- | --- |
| Producer learning to mix | Know why a mix sounds off and what to try | Tutorials, forums, trial and error |
| Band or home-studio recordist | Get live-tracked material to sit like a reference record | Reference tracks, ears, a friend |
| Experienced producer | A second opinion and fast diagnosis of masking | Analyzer plugins (iZotope Tonal Balance, spectrum analyzers) |

### What existing tools miss

| Tool type | Example | Gap |
| --- | --- | --- |
| Ableton MCP servers | [ableton-mcp](https://github.com/ahujasid/ableton-mcp), [LiveMCP](https://github.com/alaarab/livemcp), [LivePilot](https://glama.ai/mcp/servers/dreamrec/LivePilot) | Control Live from an LLM, but don't analyze audio to ground advice |
| Analyzer plugins | Spectrum, loudness, tonal-balance meters | Show measurements without interpreting them against a goal |
| AI mixing assistants | One-click "assistant" EQ and mastering plugins | Opaque single-track decisions; no reasoning about the session as a whole |

The companion combines the three: session awareness, real measurement, and explanations tied to a stated goal.

## Product scope

Version 1 is a chat-style advisor for Ableton Live. It works on a loop or section you choose and compares it against a goal and, optionally, a reference track.

### v1 features

- **Session snapshot:** read tracks, groups, sends, device chains and key parameter values from Live.
- **Analysis:** measure each track and the mix bus: loudness, spectral balance, transients, dynamics, stereo width, and masking between track pairs.
- **Reference matching:** load a reference track, compare tonal balance and dynamics, and report where the mix differs most.
- **Goal-driven advice:** "I want the drums punchy, almost hip-hop" becomes a ranked list of changes, each naming the track, the device and the setting, with the measurement that motivated it.
- **Re-measure loop:** after you make a change, the companion measures again and reports what moved.
- **Teach mode:** explains why a change works (for example, what attack time does to a transient), not just what to change.

### Example session

> **You:** Drums from the live session sound polite. I want them punchy, almost hip-hop.
>
> **Companion:** Three things stand out against your reference.
>
> 1. The kick's transient is soft: its first 10 ms are only about 4 dB above its sustain, versus about 11 dB in the reference. On the kick track's Compressor, try a slower attack (around 20 to 30 ms) so the hit passes through before compression clamps down.
> 2. The kick and bass both peak between 70 and 90 Hz, and the kick loses about 6 dB of audibility there when the bass plays. Try a narrow 3 dB cut on the bass around 80 Hz, or sidechain the bass to the kick.
> 3. The overheads carry a lot of energy at 2 to 4 kHz, which reads as "polite room." A parallel bus with heavy compression on the kit, blended low, adds density.

The numbers above are illustrative; real ones come from the analysis layer.

### Non-goals for v1

- Changing parameters automatically. The companion suggests and you turn the knob (an "apply" button can come later).
- Mastering.
- Real-time analysis during playback. v1 analyzes rendered or recorded audio.
- DAWs other than Ableton.

*Superseded, Dec 1, 2026:* audio is now captured in real time by probes while the loop plays (ADR-003). Analysis still runs after capture, so the intent of the third non-goal (no live metering in v1) holds, but its wording doesn't.

## How it works

Each request runs through a fixed sequence. Only one step involves the LLM, and that step gets structured facts, never raw audio.

1. **Capture:** you pick a section. The companion reads the session (tracks, devices, parameters) and gets audio for each track, either by rendering stems or from the recorded clip files.
2. **Measure:** the DSP layer computes a feature set per track and for the mix: integrated and short-term loudness (LUFS), crest factor, a spectrum averaged into about 30 bands, transient strength, and stereo correlation and width.
3. **Compare:** it computes relationships. Pairwise masking shows which tracks compete in which bands. The reference delta shows where the mix's tonal balance and dynamics diverge from the reference.
4. **Summarize:** findings are condensed into a compact "mix report" JSON, a few kilobytes that fit easily in context, ranked by size of deviation.
5. **Reason:** the LLM gets the mix report, the session snapshot, your goal, and a mixing knowledge base. It proposes changes, and each must cite a finding ID from the report.
6. **Check:** a validator rejects suggestions that cite no finding, name a device not on the track, or give a parameter value outside the device's range.
7. **Re-measure:** after you change something, steps 1 to 4 run again and the companion reports the delta. "Kick transient up 5 dB" closes the loop.

Steps 6 and 7 are what make the advice trustworthy: the model can't invent a problem it has no measurement for, and you can see whether its suggestion actually did what it claimed.

*Superseded, Dec 1, 2026:* in step 1, audio now comes from JUCE probes that stream each track while the loop plays once (ADR-003), and the Max for Live companion device reads the session (ADR-004). Exported stems remain only as the offline mode (Implementation Guide F6). In step 5, the LLM is Claude Code or Claude Desktop over MCP (ADR-005), and the knowledge base is served as MCP resources (F10).

## Architecture

```mermaid
flowchart LR
  subgraph Live["Ableton Live 11 Suite"]
    direction TB
    P["JUCE probe (VST3/AU)<br/>on each measured track"]
    D["Companion device (Max for Live)<br/>on the master track"]
  end
  subgraph Svc["Analyzer + MCP service (Python, local)"]
    direction TB
    L["listen / remeasure"]
    C["capture + measure + relations<br/>(deterministic)"]
    MR["Mix report<br/>findings JSON"]
    S["Session snapshot"]
    V["Validator"]
    C --> MR
  end
  LLM["Claude Code / Claude Desktop<br/>(LLM, cites finding IDs)"]
  You(("You"))

  You -- "goal" --> LLM
  LLM -- "MCP" --> L
  L -- "set loop, play, stop" --> D
  P -- "time-stamped audio" --> C
  D -- "snapshot, patches, probe map" --> S
  MR -- "MCP" --> LLM
  S -- "MCP" --> LLM
  LLM -- "validate_suggestions" --> V
  V -- "validated advice" --> You
  You -. "turn a knob, then remeasure" .-> LLM
```

*Redrawn Dec 1, 2026* to show the current architecture (ADR-003 to ADR-005, ADR-007). The original drawing showed the superseded design (AbletonOSC bridge, stems and clips as audio input) and is still in the Claude Docs original listed in [docs/README.md](README.md).

The mix report is the boundary: everything to its left is signal processing you can unit-test, and the LLM only sees what crosses it.

**Where the code lives:** Max for Live handles capture, session access and UI; it's a poor place for heavy analysis. The Python service owns all measurement behind an "audio window in, mix report out" contract, so moving from exported stems to in-Live capture changes only how audio arrives, not the analyzer.

*Superseded, Dec 1, 2026:* capture is now native JUCE probes (ADR-003), session access is one Max for Live companion device (ADR-004), and v1 has no in-Live UI (ADR-005). The Python service still owns all measurement behind the same contract.

### Components

| Component | Choice | Notes |
| --- | --- | --- |
| Session bridge | AbletonOSC remote script, or fork an existing [Ableton MCP server](https://github.com/Simon-Kansara/ableton-live-mcp-server) built on it | Reads tracks, devices and parameters; works with Live 11 |
| Audio capture | Max for Live device per track records a loop window; exported stems only during the experiment | The Live API doesn't expose audio buffers directly |
| DSP analyzer | Python: numpy, scipy, librosa, pyloudnorm | Loudness per ITU-R BS.1770; spectra on fixed bands |
| Mix report | Typed JSON schema; each finding has an ID, track, band, measure, value and delta | The contract between DSP and LLM; keep it small and versioned |
| Knowledge base | Your own notes on devices and techniques, plus Ableton's device docs | Retrieved by device and problem type |
| LLM advisor | Hosted model with structured output (suggestion with a finding ID) | Prompted with goal, report, snapshot |
| Validator | Plain code | Rejects uncited suggestions, unknown devices, out-of-range values |

*Superseded, Dec 1, 2026:*

- **Session bridge:** one Max for Live companion device on the master track, using the Live API (ADR-004). AbletonOSC was the rejected alternative.
- **Audio capture:** native JUCE probes on each measured track (ADR-003).
- **Knowledge base:** served as MCP resources by device and problem type (Implementation Guide F10).
- **LLM advisor:** Claude Code or Claude Desktop over MCP in v1 (ADR-005).
- **Validator:** checks value ranges only where the range is known (Implementation Guide, open question 13).

### A finding, concretely

```json
{
  "id": "f3",
  "type": "masking",
  "tracks": ["Kick", "Bass"],
  "band_hz": [70, 90],
  "masked_db": 6.1,
  "severity": 0.8
}
```

A suggestion then reads "cut Bass EQ Eight band 3 by 3 dB at 80 Hz, Q 2 (fixes f3)". The validator confirms that f3 exists, that EQ Eight is on the Bass track, and that the values are in range.

## Data and evaluation

The advisor design needs no labeled "good mix" dataset. That's the main reason it's feasible on public data while an auto-mixer is not.

### Public data

| Dataset | What it gives you | Use |
| --- | --- | --- |
| MUSDB18 / MUSDB18-HQ | About 150 songs as stems (drums, bass, vocals, other) plus the mix | Test the analysis layer on real stems |
| MedleyDB | Multitracks with instrument labels | Masking and instrument-specific features |
| Cambridge "Mixing Secrets" multitrack library | Hundreds of raw multitrack sessions across genres | Realistic unmixed input, close to your own sessions |
| Commercial reference tracks (your own library) | Finished mixes | Reference targets; analyzed locally, never redistributed |

Check each dataset's license; several are for non-commercial or educational use only.

### How to tell whether advice is good

1. **Measurable targets:** for objective goals ("match the reference's low-end balance," "hit -14 LUFS"), success is whether the re-measured delta shrank. This can be tested automatically.
2. **Synthetic degradation:** take a balanced stem set, break it on purpose (boost the bass masking region, squash the kick transient), and check whether the companion diagnoses and fixes the known fault. This is your regression suite.
3. **Your own A/B judgments:** for subjective goals, log blind before/after preferences as you use it. Over time that becomes a small, personal preference dataset, which is exactly the label that doesn't exist publicly.

**Feasibility verdict: high for the advisor.** Every layer can be built and tested without proprietary data.

## Risks and open questions

| Risk | Why it matters | Mitigation |
| --- | --- | --- |
| Getting audio out of Live | The Live API exposes session state but not track audio buffers | Render stems, read recorded clip files, or put a Max for Live analyzer on each track |
| Third-party plugin opacity | Parameter names on many VSTs are generic or unlabeled | Start with Ableton's built-in devices; add a mapping layer for common plugins later |
| Advice that sounds right but isn't | The LLM can produce confident, generic mixing tips | Every suggestion must cite a finding, and the re-measure loop checks it |
| Taste is subjective | "Punchy" means different things in different genres | Goals plus reference tracks anchor the target; log your own preferences |
| Live version differences | You're on Live 11; some tools target Live 12 | Pin to APIs available in Live 11 (Live Object Model, AbletonOSC) |

*Superseded, Dec 1, 2026:* "Getting audio out of Live" is now handled by JUCE probes (ADR-003); the remaining risk is tested in the F3 capture spike. For "Live version differences", the floor is Live 11 Suite with Max 8 and `[js]` (ADR-007), and session reads use the Max for Live Live API, not AbletonOSC (ADR-004).

### Open questions

- Run the analyzer as a Max for Live device (live metering, more setup) or as an external Python process working on rendered stems (simpler first)?
- Local or hosted LLM? Mix reports are small, so a hosted model is cheap, but local is fully offline.
- Should v2 apply changes directly, or stay advisory to keep you learning?

*Answered, Dec 1, 2026:* the first by ADR-005 (an external Python service, with per-track features moving into the probe later). The second by running in Claude Code or Claude Desktop over MCP in v1. The third stays open: ADR-001 defers applying changes until advice quality is proven.

## Milestones

*Superseded, Dec 1, 2026:* the build order is now the [Implementation Guide's feature list](IMPLEMENTATION.md#3-ordered-feature-list) (F1–F12). The milestones below are kept as originally written. Where each one went:

| Milestone | Now |
| --- | --- |
| 1. Experiment | Postponed. Every measurement is a placeholder until it runs. |
| 2. Analyzer service | F4–F5: the full PRD measurement set as placeholders, plus the fault suite |
| 3. Max for Live capture device | F3 (JUCE probes, ADR-003), F7 (companion device, ADR-004), F8 (one-action listen) |
| 4. Companion device and advisor | F6: MCP server and validator; chat runs in Claude Code or Claude Desktop, with no in-Live panel (ADR-005) |
| 5. Re-measure loop and teach mode | F9 (re-measure), F10 (teach mode); A/B logging and the apply button are deferred (ADR-001) |
| Not in the PRD | F1 (foundations), F2 (contracts), F11 (probe feature mode), F12 (distribution) |

There's no standalone offline v1. The riskiest assumption isn't the Ableton integration (that's solvable). It's whether measurement-grounded advice actually improves mixes. So the first step is a cheap experiment, and the product goes straight into Live.

1. **Experiment, 1 to 2 weeks:** mix a real session (the jazz drum session) with Claude Code and improvised analysis scripts. Log which measurements led to changes you liked and which advice was noise. *Done when:* you know which measurements are worth keeping, or that the approach doesn't help.
2. **Analyzer service:** formalize only the measurements that proved useful into a Python service with a fixed mix-report schema. Add the synthetic fault suite as regression tests. *Done when:* known injected faults are flagged reliably.
3. **Max for Live capture device:** per-track device that records a loop window and hands it to the service, plus Live Object Model reads for devices and parameters. *Done when:* one action in Live produces a mix report with no manual export.
4. **Companion device and advisor:** master-track device with goal input and chat panel; LLM advice with citation validation. *Done when:* advice shows up inside Live and every suggestion cites a finding.
5. **Re-measure loop and teach mode:** before/after deltas, explanations, A/B preference logging; later an optional "apply" button through the Live Object Model. *Done when:* it changes a decision you make on a real mix.
