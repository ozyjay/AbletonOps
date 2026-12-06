/* Articulation Stepper. ES5 for Max's classic js object; no Node runtime needed. */
autowatch = 1;
inlets = 1;
outlets = 3; // MIDI bytes, selected menu index, incoming CC monitor text
var cfg = {inputcc:20, inputchannel:0, format:0, invert:0, throttle:0,
    outputmode:0, outputchannel:1, outputcc:32, legato:24, staccato:25,
    pizzicato:26, velocity:100, duration:30};
var state = 0, enabled = false, lastStep = -Infinity;
var status = 0, data = [], sysex = null, discardSysex = false, pending = [];
var maxSysexBytes = 1024; // Includes the start and end status bytes.

function integer(v, lo, hi) { return Math.max(lo, Math.min(hi, Math.round(Number(v) || 0))); }
function bytes(a) { for (var i=0; i<a.length; i++) outlet(0,a[i]); }
function direction(v, mode) {
    if (mode === 0) return v === 64 ? 0 : (v > 64 ? 1 : -1); // binary offset
    if (mode === 1) return v === 0 || v === 64 ? 0 : (v < 64 ? 1 : -1); // two's complement
    if (mode === 2) return v === 0 || v === 64 ? 0 : (v > 64 ? 1 : -1); // signed bit 1
    return v === 0 || v === 64 ? 0 : (v < 64 ? 1 : -1); // signed bit 2
}
function config(key, value) {
    if (!cfg.hasOwnProperty(key)) return;
    var max = 127, min = 0;
    if (key === 'inputchannel') max = 16;
    if (key === 'outputchannel') { min=1; max=16; }
    if (key === 'format') max=3;
    if (key === 'invert' || key === 'outputmode') max=1;
    if (key === 'throttle') max=1000;
    if (key === 'duration') { min=1; max=2000; }
    if (key === 'velocity') min=1;
    value = integer(value,min,max);
    if (cfg[key] === value) return;
    flush();
    cfg[key] = value;
    lastStep = -Infinity;
}
function ready() { enabled = true; outlet(1, 'set', state); }
function select(v) {
    v = integer(v,0,2);
    var changed = v !== state;
    state = v;
    outlet(1,'set',state);
    if (changed && enabled) send();
}
function step(d) {
    if (!enabled || !d) return;
    var now = new Date().getTime();
    if (now - lastStep < cfg.throttle) return;
    lastStep = now;
    select(state + (d > 0 ? 1 : -1));
}
function previous() { step(-1); }
function next() { step(1); }
function send() {
    if (!enabled) return;
    var v = [cfg.legato,cfg.staccato,cfg.pizzicato][state];
    var ch = cfg.outputchannel-1;
    if (cfg.outputmode === 1) { bytes([176+ch,cfg.outputcc,v]); return; }
    // Release any prior generated keyswitch before triggering the next one.
    flush();
    bytes([144+ch,v,cfg.velocity]);
    var entry = {channel:ch,note:v,task:null};
    entry.task = new Task(function() {
        bytes([128+entry.channel,entry.note,0]);
        var index = pending.indexOf(entry);
        if (index >= 0) pending.splice(index,1);
    }, this);
    pending.push(entry);
    entry.task.schedule(cfg.duration);
}
function flush() {
    while (pending.length) {
        var p = pending.pop(); p.task.cancel(); bytes([128+p.channel,p.note,0]);
    }
}
function notifydeleted() { flush(); }
function message(s, a) {
    if ((s & 240) === 176) {
        var ch = (s & 15)+1;
        outlet(2,'set','Ch',ch,'CC',a[0],'Value',a[1]);
        if (a[0] === cfg.inputcc && (!cfg.inputchannel || ch === cfg.inputchannel)) {
            step(direction(a[1],cfg.format) * (cfg.invert ? -1 : 1));
            return; // selected encoder CC is always consumed, including neutral values
        }
    }
    bytes([s].concat(a));
}
function msg_int(v) {
    if (v < 0 || v > 255 || v !== Math.floor(v)) return;
    if (v >= 248) { bytes([v]); return; } // real-time does not disturb running status
    if (discardSysex) {
        if (v < 128) return;
        discardSysex = false;
        if (v === 247) return;
    }
    if (sysex !== null) {
        if (v === 247) { sysex.push(v); bytes(sysex); sysex=null; return; }
        if (v < 128) {
            if (sysex.length < maxSysexBytes - 1) {
                sysex.push(v);
            } else {
                sysex = null;
                discardSysex = true;
            }
            return;
        }
        sysex=null; // malformed SysEx interrupted by a new status
    }
    if (v >= 128) {
        data=[];
        if (v === 240) { sysex=[v]; status=0; return; }
        status=v;
        if (v === 246 || v === 247 || v === 244 || v === 245) { bytes([v]); status=0; }
        return;
    }
    if (!status) return;
    data.push(v);
    var count = status < 240 ? (((status & 240) === 192 || (status & 240) === 208) ? 1 : 2)
        : (status === 242 ? 2 : 1);
    if (data.length === count) {
        message(status,data); data=[];
        if (status >= 240) status=0;
    }
}
