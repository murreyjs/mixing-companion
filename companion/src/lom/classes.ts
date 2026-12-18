// Device classes and their device_type (F7 goals.md Decision 6). A class outside these lists
// fires D6.unknown_class (Decision 15) and is reported as builtin. The built-in names are Live
// 11's as far as they're known; Phase 8 and the diagnostic in real sets correct the list.
import type { Snapshot } from "../contracts";

export type DeviceType = Snapshot["tracks"][number]["devices"][number]["device_type"];

/** Live 11's VST2 and VST3 plug-ins share this class, and no property tells them apart. */
export const VST_CLASS = "PluginDevice";
export const AU_CLASS = "AuPluginDevice";
export const MAX_FOR_LIVE_CLASSES = ["MxDeviceAudioEffect", "MxDeviceInstrument", "MxDeviceMidiEffect"];

export const BUILTIN_CLASSES = [
  // Audio effects.
  "Amp", "AutoFilter", "AutoPan", "BeatRepeat", "Cabinet", "ChannelEq", "Chorus", "Chorus2",
  "Compressor2", "Corpus", "CrossDelay", "Delay", "DrumBuss", "Echo", "Eq8", "Erosion",
  "FilterDelay", "FilterEQ3", "Flanger", "FrequencyShifter", "Gate", "GlueCompressor", "GrainDelay",
  "Hybrid", "Limiter", "Looper", "MultibandDynamics", "Overdrive", "Pedal", "Phaser", "PhaserNew",
  "PingPongDelay", "Redux", "Redux2", "Resonator", "Reverb", "Saturator", "Shifter",
  "SpectralResonator", "SpectralTime", "Spectrum", "SpectrumAnalyzer", "StereoGain", "Tuner",
  "Vinyl", "Vocoder", "ProxyAudioEffectDevice",
  // Instruments.
  "Collision", "Drift", "InstrumentImpulse", "InstrumentVector", "LoungeLizard", "MultiSampler",
  "Operator", "OriginalSimpler", "StringStudio", "UltraAnalog", "ProxyInstrumentDevice",
  // MIDI effects.
  "MidiArpeggiator", "MidiChord", "MidiNoteLength", "MidiPitcher", "MidiRandom", "MidiScale",
  "MidiVelocity",
  // Racks.
  "AudioEffectGroupDevice", "InstrumentGroupDevice", "MidiEffectGroupDevice", "DrumGroupDevice",
];

/** The device_type for a class_name, and whether the class is one of the known ones. */
export function deviceType(className: string): { type: DeviceType; known: boolean } {
  if (className === VST_CLASS) return { type: "vst3", known: true };
  if (className === AU_CLASS) return { type: "au", known: true };
  if (className.indexOf("MxDevice") === 0) {
    return { type: "max_for_live", known: MAX_FOR_LIVE_CLASSES.indexOf(className) >= 0 };
  }
  return { type: "builtin", known: BUILTIN_CLASSES.indexOf(className) >= 0 };
}
