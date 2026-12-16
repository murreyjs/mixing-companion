// F7 Phase 3 spike: throwaway Live API checks for Max's [js] (ES5 only).
// Not part of the device. Each message runs one check and logs through
// [node.script spike-node.js] to out/spike.log. See README.md.

autowatch = 1;
inlets = 1;
outlets = 1;

var TAG_MAX = 1048575; // 2^20 - 1, the Probe ID range (goals Decision 2)

// ---------------------------------------------------------------- logging

function log(line) {
    post(line + "\n");
    outlet(0, "log", String(line));
}

function now() {
    return new Date().getTime();
}

// ------------------------------------------------------------ LOM helpers

var A = null; // one shared LiveAPI, re-pointed by path

function api() {
    if (A === null) {
        A = new LiveAPI("live_set");
    }
    return A;
}

function flat(r) {
    if (r === undefined || r === null) {
        return r;
    }
    if (r instanceof Array) {
        if (r.length === 1) {
            return r[0];
        }
        return r.join(" ");
    }
    return r;
}

function g(path, prop) {
    var a = api();
    a.path = path;
    return flat(a.get(prop));
}

function graw(path, prop) {
    var a = api();
    a.path = path;
    return a.get(prop);
}

function count(path, child) {
    var a = api();
    a.path = path;
    return a.getcount(child);
}

function exists(path) {
    var a = api();
    a.path = path;
    return Number(a.id) !== 0;
}

function strFor(path, value) {
    var a = api();
    a.path = path;
    return flat(a.call("str_for_value", value));
}

// Every track: song.tracks, then return_tracks, then master_track (Decision 6).
function tracks() {
    var out = [];
    var i;
    var n = count("live_set", "tracks");
    for (i = 0; i < n; i++) {
        out.push({ path: "live_set tracks " + i, label: "track " + i });
    }
    n = count("live_set", "return_tracks");
    for (i = 0; i < n; i++) {
        out.push({ path: "live_set return_tracks " + i, label: "return " + i });
    }
    out.push({ path: "live_set master_track", label: "master" });
    return out;
}

// Devices on a chain, recursing into rack chains. depth 0 is the track's own chain.
function devices(chainPath, depth, out) {
    var n = count(chainPath, "devices");
    var i;
    var j;
    var p;
    var nc;
    out = out || [];
    for (i = 0; i < n; i++) {
        p = chainPath + " devices " + i;
        out.push({ path: p, depth: depth, index: i });
        if (Number(g(p, "can_have_chains")) === 1) {
            nc = count(p, "chains");
            for (j = 0; j < nc; j++) {
                devices(p + " chains " + j, depth + 1, out);
            }
        }
    }
    return out;
}

function devLabel(d) {
    return d.path + " [" + g(d.path, "class_name") + "] \"" + g(d.path, "name") + "\"";
}

function findParam(devPath, name) {
    var n = count(devPath, "parameters");
    var i;
    for (i = 0; i < n; i++) {
        if (g(devPath + " parameters " + i, "name") === name) {
            return devPath + " parameters " + i;
        }
    }
    return null;
}

// --------------------------------------------------- check 1: identity

// Decision 2: parse the display string first, else scale or round the value.
function decodeTag(value, min, max, display) {
    var m = /^\s*(\d+)\s*$/.exec(String(display));
    if (m) {
        return { tag: Number(m[1]), via: "display" };
    }
    if (Number(max) <= 1) {
        return { tag: Math.round(Number(value) * TAG_MAX), via: "scaled 0..1" };
    }
    return { tag: Math.round(Number(value)), via: "rounded value" };
}

function identity() {
    var ts = tracks();
    var t;
    var ds;
    var d;
    var pp;
    var v;
    var mn;
    var mx;
    var disp;
    var dec;
    var found = 0;
    var i;
    var k;
    log("== identity");
    for (i = 0; i < ts.length; i++) {
        t = ts[i];
        ds = devices(t.path, 0);
        for (k = 0; k < ds.length; k++) {
            d = ds[k];
            pp = findParam(d.path, "Probe ID");
            if (pp === null) {
                if (/Plugin/.test(String(g(d.path, "class_name")))) {
                    log("plug-in without Probe ID: " + devLabel(d) + " params=" + count(d.path, "parameters"));
                }
                continue;
            }
            found++;
            v = g(pp, "value");
            mn = g(pp, "min");
            mx = g(pp, "max");
            disp = strFor(pp, v);
            dec = decodeTag(v, mn, mx, disp);
            log("probe on " + t.label + " \"" + g(t.path, "name") + "\" depth=" + d.depth +
                " chain_index=" + d.index + ": " + devLabel(d));
            log("  param " + pp + " value=" + v + " min=" + mn + " max=" + mx +
                " is_quantized=" + g(pp, "is_quantized") + " str_for_value=\"" + disp + "\"" +
                " original_name=\"" + g(pp, "original_name") + "\" state=" + g(pp, "state") +
                " automation_state=" + g(pp, "automation_state"));
            log("  decoded tag=" + dec.tag + " via " + dec.via +
                " (alt: scaled=" + Math.round(Number(v) * TAG_MAX) + " rounded=" + Math.round(Number(v)) + ")");
        }
    }
    log("identity: " + found + " probe(s) found");
}

// ---------------------------------------------------- check 2: latency

function latency() {
    var ts = tracks();
    var i;
    var k;
    var ds;
    var d;
    var lat;
    var upstream;
    log("== latency");
    for (i = 0; i < ts.length; i++) {
        ds = devices(ts[i].path, 0);
        upstream = 0;
        log(ts[i].label + " \"" + g(ts[i].path, "name") + "\"");
        for (k = 0; k < ds.length; k++) {
            d = ds[k];
            lat = Number(g(d.path, "latency_in_samples"));
            log("  " + new Array(d.depth + 1).join("  ") + devLabel(d) + " latency_in_samples=" + lat +
                (d.depth === 0 ? " upstream_sum=" + upstream : ""));
            if (d.depth === 0) {
                upstream += lat;
            }
        }
    }
}

var latObs = [];

function latency_observe() {
    var ts = tracks();
    var i;
    var k;
    var ds;
    var o;
    latency_stop();
    log("== latency_observe");
    for (i = 0; i < ts.length; i++) {
        ds = devices(ts[i].path, 0);
        for (k = 0; k < ds.length; k++) {
            o = new LiveAPI(latCallback, ds[k].path);
            o.property = "latency_in_samples";
            latObs.push(o);
        }
    }
    log("latency_observe: watching " + latObs.length + " device(s); change Lookahead now");
}

function latCallback(args) {
    log("latency change: " + this.path + " -> " + JSON.stringify(args));
}

function latency_stop() {
    var i;
    for (i = 0; i < latObs.length; i++) {
        latObs[i].property = "";
    }
    if (latObs.length > 0) {
        log("latency_stop: released " + latObs.length);
    }
    latObs = [];
}

// ------------------------------------------------ check 3: plug-in format

function formats() {
    var ts = tracks();
    var i;
    var k;
    var ds;
    var cls;
    var a;
    log("== formats");
    for (i = 0; i < ts.length; i++) {
        ds = devices(ts[i].path, 0);
        for (k = 0; k < ds.length; k++) {
            cls = String(g(ds[k].path, "class_name"));
            if (!/Plugin/.test(cls)) {
                continue;
            }
            log(devLabel(ds[k]) + " class_display_name=\"" + g(ds[k].path, "class_display_name") +
                "\" type=" + g(ds[k].path, "type") + " params=" + count(ds[k].path, "parameters"));
            a = api();
            a.path = ds[k].path;
            log("  info:\n" + a.info);
            log("  presets=" + JSON.stringify(graw(ds[k].path, "presets")) +
                " selected_preset_index=" + g(ds[k].path, "selected_preset_index"));
        }
    }
}

// -------------------------------------------- check 4: routing and mixer

function routingName(raw) {
    var i;
    var s;
    if (!(raw instanceof Array)) {
        return "?";
    }
    for (i = 0; i < raw.length; i++) {
        s = String(raw[i]);
        if (s.charAt(0) === "{") {
            try {
                return JSON.parse(s).display_name;
            } catch (e) {
                return "unparsed";
            }
        }
    }
    return "?";
}

function paramLine(pp) {
    var v = g(pp, "value");
    return "\"" + g(pp, "name") + "\" value=" + v + " min=" + g(pp, "min") + " max=" + g(pp, "max") +
        " str=\"" + strFor(pp, v) + "\"";
}

function routing() {
    var ts = tracks();
    var i;
    var k;
    var t;
    var m;
    var ns;
    var rt;
    var rc;
    var fields = ["is_foldable", "is_grouped", "group_track", "has_midi_input", "has_audio_input",
        "has_midi_output", "has_audio_output", "can_be_armed", "is_visible", "mute", "solo", "muted_via_solo"];
    log("== routing");
    for (i = 0; i < ts.length; i++) {
        t = ts[i];
        log(t.label + " \"" + g(t.path, "name") + "\"");
        for (k = 0; k < fields.length; k++) {
            log("  " + fields[k] + "=" + JSON.stringify(graw(t.path, fields[k])));
        }
        rt = graw(t.path, "output_routing_type");
        rc = graw(t.path, "output_routing_channel");
        log("  output_routing_type raw=" + JSON.stringify(rt) + " -> \"" + routingName(rt) + "\"");
        log("  output_routing_channel raw=" + JSON.stringify(rc) + " -> \"" + routingName(rc) + "\"");
        m = t.path + " mixer_device";
        log("  volume " + paramLine(m + " volume"));
        log("  panning " + paramLine(m + " panning"));
        ns = count(m, "sends");
        log("  sends count=" + ns);
        for (k = 0; k < ns; k++) {
            log("    send " + k + " " + paramLine(m + " sends " + k));
        }
    }
}

// ------------------------------------------------ check 5: environment

function env() {
    var app;
    log("== env");
    log("typeof JSON=" + typeof JSON + " JSON.stringify=" + typeof (JSON && JSON.stringify) +
        " Task=" + typeof Task + " LiveAPI=" + typeof LiveAPI + " Dict=" + typeof Dict);
    log("Date.now=" + typeof Date.now + " Array.isArray=" + typeof Array.isArray +
        " Object.keys=" + typeof Object.keys + " forEach=" + typeof [].forEach);
    log("max.version=" + max.version + " max.os=" + max.os + " max.arch=" + max.arch);
    app = new LiveAPI("live_app");
    log("Live " + flat(app.call("get_major_version")) + "." + flat(app.call("get_minor_version")) +
        "." + flat(app.call("get_bugfix_version")));
    log("live_set tempo=" + g("live_set", "tempo") + " sample rate: read from Live's preferences");
    log("companion.js: check the Max console for the line \"mixcompanion lom 0.1.0\"");
}

// --------------------------------------- check 6: message size and soak

var TRICKY = "q\"uo\\te, comma; semi {brace} [bracket] $1 #0 éüß 日本 🎛 tab\t ";

function hash(s) {
    var h = 5381;
    var i;
    for (i = 0; i < s.length; i++) {
        h = ((h * 33) ^ s.charCodeAt(i)) >>> 0;
    }
    return h;
}

function payload(kb, seq) {
    var pad = TRICKY;
    var body;
    while (pad.length < kb * 1024) {
        pad = pad + pad;
    }
    pad = pad.substring(0, kb * 1024);
    body = { seq: seq, kb: kb, n: pad.length, h: hash(pad), pad: pad, nested: { a: [1, true, null, "x"] } };
    return JSON.stringify(body);
}

var trip = null; // the run in flight

function sizes() {
    startRun([10, 100, 1000], 1, "sizes");
}

function soak(n, kb) {
    startRun([kb || 100], n || 100, "soak");
}

function startRun(sizesKb, reps, name) {
    var plan = [];
    var i;
    var r;
    for (i = 0; i < sizesKb.length; i++) {
        for (r = 0; r < reps; r++) {
            plan.push(sizesKb[i]);
        }
    }
    trip = { name: name, plan: plan, at: 0, ok: 0, bad: 0, times: [], sent: "", t0: 0, start: now() };
    log("== " + name + " " + reps + " x " + sizesKb.join("/") + " KB");
    sendNext();
}

function sendNext() {
    if (trip.at >= trip.plan.length) {
        finishRun();
        return;
    }
    trip.sent = payload(trip.plan[trip.at], trip.at);
    trip.t0 = now();
    outlet(0, "echo", trip.sent);
}

function echo_back(s) {
    var dt = now() - trip.t0;
    var same = String(s) === trip.sent;
    var kb = trip.plan[trip.at];
    trip.times.push(dt);
    if (same) {
        trip.ok++;
    } else {
        trip.bad++;
        log("MISMATCH seq=" + trip.at + " kb=" + kb + " sent_len=" + trip.sent.length +
            " got_len=" + String(s).length + " got_head=" + String(s).substring(0, 120));
    }
    if (trip.plan.length <= 10) {
        log(trip.name + " " + kb + " KB: " + (same ? "intact" : "CHANGED") + " round trip " + dt + " ms");
    }
    trip.at++;
    sendNext();
}

function finishRun() {
    var sum = 0;
    var mx = 0;
    var i;
    for (i = 0; i < trip.times.length; i++) {
        sum += trip.times[i];
        mx = Math.max(mx, trip.times[i]);
    }
    log(trip.name + " done: ok=" + trip.ok + " bad=" + trip.bad + " mean=" +
        (sum / Math.max(1, trip.times.length)).toFixed(1) + " ms max=" + mx + " ms total=" + (now() - trip.start) + " ms");
}

// ---------------------------------------------------- check 7: cost

// Every parameter on every device (racks included), as the reader would see them.
function allParams() {
    var ts = tracks();
    var out = [];
    var nd = 0;
    var i;
    var k;
    var j;
    var ds;
    var np;
    for (i = 0; i < ts.length; i++) {
        ds = devices(ts[i].path, 0);
        nd += ds.length;
        for (k = 0; k < ds.length; k++) {
            np = count(ds[k].path, "parameters");
            for (j = 0; j < np; j++) {
                out.push(ds[k].path + " parameters " + j);
            }
        }
    }
    return { tracks: ts.length, devices: nd, params: out };
}

function walk() {
    var t0 = now();
    var all = allParams();
    var t1 = now();
    var i;
    var p;
    var v;
    var sink = 0;
    log("== walk");
    for (i = 0; i < all.params.length; i++) {
        p = all.params[i];
        v = g(p, "value");
        sink += String(g(p, "name")).length + String(g(p, "min")).length + String(g(p, "max")).length;
        sink += String(g(p, "is_quantized")).length + String(strFor(p, v)).length;
    }
    log("walk: tracks=" + all.tracks + " devices=" + all.devices + " params=" + all.params.length +
        " enumerate=" + (t1 - t0) + " ms read=" + (now() - t1) + " ms (" +
        ((now() - t1) / Math.max(1, all.params.length)).toFixed(3) + " ms/param) sink=" + sink);
    walkById(all.params);
}

// The same reads by object id instead of by path, then a refresh: value and display only.
function walkById(paths) {
    var a = api();
    var ids = [];
    var t0 = now();
    var t1;
    var i;
    var v;
    var sink = 0;
    var n = paths.length;
    for (i = 0; i < n; i++) {
        a.path = paths[i];
        ids.push(Number(a.id));
    }
    t1 = now();
    log("walk by id: resolved " + n + " ids in " + (t1 - t0) + " ms");
    for (i = 0; i < n; i++) {
        a.id = ids[i];
        v = flat(a.get("value"));
        sink += String(flat(a.get("name"))).length + String(flat(a.get("min"))).length;
        sink += String(flat(a.get("max"))).length + String(flat(a.get("is_quantized"))).length;
        sink += String(flat(a.call("str_for_value", v))).length;
    }
    log("walk by id, full read: " + (now() - t1) + " ms (" + ((now() - t1) / Math.max(1, n)).toFixed(3) +
        " ms/param) sink=" + sink);
    t1 = now();
    sink = 0;
    for (i = 0; i < n; i++) {
        a.id = ids[i];
        v = flat(a.get("value"));
        sink += String(flat(a.call("str_for_value", v))).length;
    }
    log("walk by id, value and display only: " + (now() - t1) + " ms (" +
        ((now() - t1) / Math.max(1, n)).toFixed(3) + " ms/param) sink=" + sink);
    t1 = now();
    sink = 0;
    for (i = 0; i < n; i++) {
        a.id = ids[i];
        sink += String(flat(a.get("value"))).length;
    }
    log("walk by id, value only: " + (now() - t1) + " ms (" + ((now() - t1) / Math.max(1, n)).toFixed(3) +
        " ms/param) sink=" + sink);
}

var obs = [];
var obsCount = 0;
var obsSince = 0;

function obsCallback() {
    obsCount++;
}

function observe_all() {
    var t0;
    var all;
    var i;
    var o;
    observe_stop();
    log("== observe_all");
    all = allParams();
    t0 = now();
    for (i = 0; i < all.params.length; i++) {
        o = new LiveAPI(obsCallback, all.params[i]);
        o.property = "value";
        obs.push(o);
    }
    log("observe_all: " + obs.length + " observers registered in " + (now() - t0) + " ms; " +
        obsCount + " callbacks during registration");
    obsCount = 0;
    obsSince = now();
}

function observe_report() {
    var dt = (now() - obsSince) / 1000;
    log("observe_report: observers=" + obs.length + " callbacks=" + obsCount + " in " + dt.toFixed(1) +
        " s = " + (obsCount / Math.max(dt, 0.001)).toFixed(1) + "/s");
    obsCount = 0;
    obsSince = now();
}

function observe_stop() {
    var t0 = now();
    var i;
    var n = obs.length;
    for (i = 0; i < obs.length; i++) {
        obs[i].property = "";
    }
    obs = [];
    if (n > 0) {
        log("observe_stop: released " + n + " in " + (now() - t0) + " ms");
    }
}

// ------------------------------------------------ build the spike patch

function build() {
    var p = this.patcher;
    var me = this.box;
    var x = me.rect[0];
    var y = me.rect[1];
    var msgs = ["identity", "latency", "latency_observe", "latency_stop", "formats", "routing", "env",
        "sizes", "soak 100 100", "soak 100 1000", "walk", "observe_all", "observe_report", "observe_stop",
        "reset_log"];
    var i;
    var m;
    var node;
    var comp;
    for (i = 0; i < msgs.length; i++) {
        m = p.newdefault(x + (i % 5) * 110, y - 150 + Math.floor(i / 5) * 30, "message");
        m.message("set", msgs[i]);
        p.connect(m, 0, me, 0);
    }
    node = p.newdefault(x, y + 60, "node.script", "spike-node.js", "@autostart", 1);
    p.connect(me, 0, node, 0);
    p.connect(node, 0, me, 0);
    comp = p.newdefault(x + 300, y + 60, "js", "companion.js");
    log("build: " + msgs.length + " message boxes, [node.script spike-node.js] and [js companion.js] (" +
        (comp ? "created" : "failed") + ")");
}

function reset_log() {
    outlet(0, "reset_log");
}

// Node to [js]: [node.script] builds the payload, so the size isn't capped by the
// [js] to [node.script] direction (32,767 bytes, found by `sizes`).
var gen = null;

function nodegen(kb, n) {
    gen = { kb: kb || 100, left: n || 1, ok: 0, bad: 0, lens: {} };
    log("== nodegen " + gen.left + " x " + gen.kb + " KB from node");
    outlet(0, "gen", gen.kb, gen.left);
}

function gen_back(s) {
    var str = String(s);
    var body = null;
    var why = "";
    try {
        body = JSON.parse(str);
    } catch (e) {
        why = "JSON.parse failed";
    }
    if (body !== null && (body.pad.length !== body.n || hash(body.pad) !== body.h)) {
        why = "pad or hash differs";
    }
    if (why === "") {
        gen.ok++;
    } else {
        gen.bad++;
    }
    gen.lens[str.length] = true;
    gen.left--;
    if (gen.left <= 0 || why !== "") {
        log("nodegen " + gen.kb + " KB: ok=" + gen.ok + " bad=" + gen.bad + " got_len=" + str.length +
            (why ? " " + why + " tail=" + str.substring(str.length - 60) : " intact"));
    }
}

// `build` set multi-word message boxes as one symbol ("soak 100 100"), so split them here.
function anything() {
    var parts = String(messagename).split(" ");
    var args = parts.slice(1).concat(arrayfromargs(arguments));
    var i;
    for (i = 0; i < args.length; i++) {
        args[i] = Number(args[i]);
    }
    if (parts[0] === "soak") {
        soak(args[0], args[1]);
    } else if (parts[0] === "nodegen") {
        nodegen(args[0], args[1]);
    } else {
        log("unknown message: " + messagename);
    }
}
