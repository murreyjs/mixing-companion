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

write(`spike-node ready: node ${process.version} pid ${process.pid} rss=${process.memoryUsage().rss}`);
