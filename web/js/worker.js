// Runs the wave off the main thread, one run at a time.
//
// In:  {type: "load", floor}
//      {type: "start", id, coarsen, stepFactor, quake, untilMinutes, pace, still}
//      {type: "pause" | "resume" | "stop", id}
// Out: {type: "frame", id, minutes, nx, ny, eta}, at most 30 a second
//      {type: "exploded", id, minutes}, then frames for a while: the errors spread
//      {type: "done", id, seconds}, the pure computing time
//
// pace is in ocean minutes per second; without it the run is as fast as it can
// be. With still only the last frame is sent. Messages about any run but the current one are ignored.
import { uplift } from "./source.js";
import { coarsen, createRun } from "./waves.js";

const SLICE = 10; // ms of computing before the message queue gets its turn
const FRAME = 1000 / 30; // ms
const LIMIT = 1e30; // metres; an exploded run goes on until here, then it ends

let floor = null;
let current = null;

// setTimeout waits at least 4 ms, a message to oneself does not. Both carry the
// id of their run: what an older run still had on its way must not wake a new one.
const channel = new MessageChannel();
channel.port1.onmessage = ({ data: id }) => work(id);
channel.port1.unref?.(); // only in Node: do not keep the tests alive

function send(type, run, extra = {}) {
  const eta = run.sim.eta.slice();
  const { nx, ny } = run.floor;
  self.postMessage({ type, id: run.id, minutes: run.sim.minutes, nx, ny, eta, ...extra }, [
    eta.buffer,
  ]);
}

function start(message) {
  const grid = message.coarsen > 1 ? coarsen(floor, message.coarsen) : floor;
  current = {
    id: message.id,
    floor: grid,
    sim: createRun(grid, uplift(grid, message.quake), {
      stepFactor: message.stepFactor,
      limit: LIMIT,
    }),
    until: message.untilMinutes,
    pace: message.pace || Infinity,
    still: Boolean(message.still),
    paused: false,
    reported: false, // the explosion
    waiting: false,
    computing: 0, // ms
    shown: 0, // ocean minutes that should be reached by now
    clock: performance.now(),
    lastFrame: -Infinity,
  };
  if (!current.still) send("frame", current);
  next();
}

function next(delay = 0) {
  if (!current || current.paused || current.waiting) return;
  current.waiting = true;
  if (delay > 0) setTimeout(work, delay, current.id);
  else channel.port2.postMessage(current.id);
}

function work(id) {
  const run = current;
  if (run?.id !== id || !run.waiting) return;
  run.waiting = false;
  if (run.paused) return;

  const begin = performance.now();
  // after a long break go on from here instead of catching up
  if (run.pace === Infinity) run.shown = Infinity; // Infinity * 0 would be NaN
  else run.shown += (run.pace * Math.min(begin - run.clock, 100)) / 1000;
  run.clock = begin;
  const goal = Math.min(run.until, run.shown);
  let now = begin;
  while (run.sim.minutes < goal && !run.sim.over && now - begin < SLICE) {
    run.sim.advance(1);
    now = performance.now();
  }
  run.computing += now - begin;
  if (run.pace !== Infinity) run.shown = Math.min(run.shown, run.sim.minutes + run.pace / 10);

  if (run.sim.explodedAt !== null && !run.reported) {
    run.reported = true;
    self.postMessage({ type: "exploded", id: run.id, minutes: run.sim.explodedAt });
  }
  if (run.sim.over) {
    current = null;
    send("frame", run);
    return;
  }
  const finished = run.sim.minutes >= run.until;
  if (finished || (!run.still && now - run.lastFrame >= FRAME)) {
    run.lastFrame = now;
    send("frame", run);
  }
  if (finished) {
    current = null;
    self.postMessage({ type: "done", id: run.id, seconds: run.computing / 1000 });
    return;
  }
  next(run.sim.minutes >= goal ? 8 : 0);
}

self.onmessage = ({ data: message }) => {
  if (message.type === "load") {
    floor = message.floor;
  } else if (message.type === "start") {
    start(message);
  } else if (current && message.id === current.id) {
    if (message.type === "stop") current = null;
    if (message.type === "pause") current.paused = true;
    if (message.type === "resume" && current.paused) {
      current.paused = false;
      current.clock = performance.now();
      next();
    }
  }
};
