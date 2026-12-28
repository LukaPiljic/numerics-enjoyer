// worker.js driven through a fake `self`.
import assert from "node:assert/strict";
import test from "node:test";
import { setTimeout as sleep } from "node:timers/promises";

import { floor, reference } from "./helpers.js";

const sent = [];
globalThis.self = { postMessage: (message) => sent.push(message) };
await import("../../web/js/worker.js");
const tell = (message) => globalThis.self.onmessage({ data: message });
const begin = (id, options = {}) =>
  tell({
    type: "start",
    id,
    coarsen: 1,
    stepFactor: 0.7,
    quake: reference.quake,
    untilMinutes: 660,
    ...options,
  });
const of = (id, type) => sent.filter((m) => m.id === id && m.type === type);

async function until(condition, what) {
  for (let n = 0; n < 1000; n++) {
    if (condition()) return;
    await sleep(5);
  }
  assert.fail(`waited too long for ${what}`);
}

tell({ type: "load", floor });

test("a run sends frames in order and ends with done", async () => {
  const start = performance.now();
  begin(1);
  await until(() => of(1, "done").length, "the end");
  const minutes = of(1, "frame").map((m) => m.minutes);
  assert.equal(minutes[0], 0);
  assert.ok(minutes.at(-1) >= 660);
  assert.deepEqual(minutes, [...minutes].sort((a, b) => a - b));
  assert.equal(of(1, "frame")[0].eta.length, floor.nx * floor.ny);
  // the computing time of the race: a full-speed run does little else
  const share = of(1, "done")[0].seconds / ((performance.now() - start) / 1000);
  assert.ok(share > 0.3 && share <= 1, `${share} of the time`);
});

test("pause stops the frames, resume goes on", async () => {
  begin(2, { pace: 40 });
  await until(() => of(2, "frame").length > 3, "frames");
  tell({ type: "pause", id: 2 });
  await sleep(30);
  const count = of(2, "frame").length;
  await sleep(120);
  assert.equal(of(2, "frame").length, count);
  tell({ type: "resume", id: 2 });
  await until(() => of(2, "frame").length > count, "frames after the pause");
  tell({ type: "stop", id: 2 });
});

test("a paced run keeps its pace", async () => {
  begin(3, { pace: 100 });
  const start = performance.now();
  await sleep(600);
  const expected = (performance.now() - start) / 10;
  const reached = of(3, "frame").at(-1).minutes;
  assert.ok(reached > 0.5 * expected && reached < 1.3 * expected + 3, `${reached} minutes`);
  tell({ type: "stop", id: 3 });
});

test("messages with an old id are ignored", async () => {
  begin(4, { pace: 40 });
  begin(5, { pace: 40 });
  tell({ type: "stop", id: 4 });
  await until(() => of(5, "frame").length > 3, "frames of the new run");
  assert.equal(of(4, "frame").length, 1);
  tell({ type: "stop", id: 5 });
});

test("many restarts leave one loop, not one for each", async () => {
  const { setTimeout: real } = globalThis;
  let timers = 0;
  for (let id = 40; id < 80; id++) begin(id, { pace: 40 });
  await sleep(200);
  globalThis.setTimeout = (...all) => (timers++, real(...all));
  await sleep(400);
  globalThis.setTimeout = real;
  tell({ type: "stop", id: 79 });
  // the one loop waits 8 ms between two looks at the clock
  assert.ok(timers > 3 && timers < 70, `${timers} timers in 400 ms`);
});

test("an explosion is reported once, spreads for a while and ends", async () => {
  begin(6, { stepFactor: 1.3, pace: 300 });
  await until(() => of(6, "exploded").length, "the explosion");
  const early = of(6, "frame").length;
  // frames come every 33 ms: none for 200 ms means that the run has ended
  let count = -1;
  for (let n = 0; n < 50 && of(6, "frame").length !== count; n++) {
    count = of(6, "frame").length;
    await sleep(200);
  }
  assert.equal(of(6, "frame").length, count);
  assert.ok(count > early, "the errors did not spread");
  assert.equal(of(6, "exploded").length, 1);
  assert.equal(of(6, "done").length, 0);
  assert.ok(of(6, "exploded")[0].minutes > 0);
});

test("a still run sends only its last frame", async () => {
  begin(90, { still: true, untilMinutes: 120 });
  await until(() => of(90, "done").length, "the end");
  assert.equal(of(90, "frame").length, 1);
  assert.ok(of(90, "frame")[0].minutes >= 120);
});

test("a run at full speed starts even if the clock is coarse", async () => {
  // Firefox and Safari round performance.now(): the first difference can be 0,
  // and Infinity * 0 is not a number
  const exact = performance.now;
  performance.now = () => Math.floor(exact.call(performance) / 50) * 50;
  try {
    begin(91, { untilMinutes: 60 });
    await until(() => of(91, "done").length, "the end");
  } finally {
    performance.now = exact;
  }
});
