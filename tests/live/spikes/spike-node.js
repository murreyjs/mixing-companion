// F7 Phase 3 spike: the [node.script] half. Echoes `echo` strings back to
// [js] and appends `log` lines to out/spike.log so the agent can read results
// without copying the Max console. Throwaway; not part of the device.
"use strict";

const fs = require("fs");
const path = require("path");
const maxApi = require("max-api");

const outDir = path.join(__dirname, "out");
const logFile = path.join(outDir, "spike.log");
fs.mkdirSync(outDir, { recursive: true });

function write(line) {
  fs.appendFileSync(logFile, `${new Date().toISOString()} ${line}\n`);
}

function joined(args) {
  return args.map(String).join(" ");
}

maxApi.addHandler("log", (...args) => {
  write(joined(args));
});

maxApi.addHandler("reset_log", () => {
  fs.writeFileSync(logFile, "");
  write(`log reset; node ${process.version} pid ${process.pid}`);
});

maxApi.addHandler("echo", (...args) => {
  const s = joined(args);
  let note = `node got echo: atoms=${args.length} len=${s.length} bytes=${Buffer.byteLength(s)}`;
  let notable = args.length !== 1;
  try {
    const body = JSON.parse(s);
    const intact = body.pad.length === body.n;
    note += ` seq=${body.seq} kb=${body.kb} pad_intact=${intact}`;
    // The first three (all of `sizes`, the start of a soak) and any damage; soak runs would flood the file.
    notable = notable || !intact || body.seq < 3;
  } catch (e) {
    note += ` JSON.parse failed: ${e.message}`;
    notable = true;
  }
  if (notable) {
    write(note);
  }
  maxApi.outlet("echo_back", s);
});

// The same payload as spike.js's payload(): JSON with a tricky padding string and its hash.
const TRICKY = "q\"uo\\te, comma; semi {brace} [bracket] $1 #0 éüß 日本 🎛 tab\t ";

function hash(s) {
  let h = 5381;
  for (let i = 0; i < s.length; i++) {
    h = (Math.imul(h, 33) ^ s.charCodeAt(i)) >>> 0;
  }
  return h;
}

maxApi.addHandler("gen", async (kb, n) => {
  let pad = TRICKY;
  while (pad.length < kb * 1024) pad += pad;
  pad = pad.substring(0, kb * 1024);
  for (let seq = 0; seq < n; seq++) {
    const s = JSON.stringify({ seq, kb, n: pad.length, h: hash(pad), pad });
    if (seq === 0) write(`node gen: ${n} x len=${s.length} bytes=${Buffer.byteLength(s)}`);
    await maxApi.outlet("gen_back", s);
  }
});

write(`spike-node ready: node ${process.version} pid ${process.pid} rss=${process.memoryUsage().rss}`);
