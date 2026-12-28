// The browser's wave against Python's, and what happens when it explodes.
import assert from "node:assert/strict";
import test from "node:test";

import { uplift } from "../../web/js/source.js";
import { coarsen, createRun, stepLimit } from "../../web/js/waves.js";
import { float32, floor, largest, reference } from "./helpers.js";

const start = (options) => createRun(floor, uplift(floor, reference.quake), options);

test("same step limit as Python", () => {
  const expected = reference.step_limit;
  assert.ok(Math.abs(stepLimit(floor) - expected) < 1e-6 * expected);
});

test("same waves as Python", () => {
  const run = start();
  run.advance(reference.steps);
  const expected = float32(reference.eta_every_third_f4);
  const scale = largest(expected);
  assert.ok(scale > 0.05, "the reference is flat");
  let n = 0;
  for (let j = 0; j < floor.ny; j += 3) {
    for (let i = 0; i < floor.nx; i += 3) {
      const error = Math.abs(run.eta[j * floor.nx + i] - expected[n++]);
      assert.ok(error < 1e-5 * scale, `row ${j}, column ${i}: off by ${error}`);
    }
  }
  assert.equal(n, expected.length);
});

test("records follow the points", () => {
  const run = start({ points: reference.points });
  run.advance(reference.steps);
  const expected = float32(reference.records_f4);
  const length = reference.steps + 1;
  run.records.forEach((record, p) => {
    assert.equal(record.length, length);
    const python = expected.subarray(p * length, (p + 1) * length);
    const scale = largest(python);
    record.forEach((height, n) => assert.ok(Math.abs(height - python[n]) < 1e-5 * scale));
  });
});

test("a step factor of 1.3 explodes, and the run stops", () => {
  const run = start({ stepFactor: 1.3 });
  run.advance(2000);
  assert.ok(run.explodedAt > 0);
  const { steps } = run;
  assert.ok(steps < 2000);
  run.advance(10);
  assert.equal(run.steps, steps);
});

test("with a higher limit an exploded run goes on, and still ends", () => {
  const run = start({ stepFactor: 1.3, limit: 1e30 });
  run.advance(5000);
  const plain = start({ stepFactor: 1.3 });
  plain.advance(5000);
  assert.equal(run.explodedAt, plain.explodedAt);
  assert.ok(run.over && run.steps > plain.steps + 50 && run.steps < 5000);
});

test("a new run after an explosion is clean", () => {
  start({ stepFactor: 1.3 }).advance(2000);
  const run = start();
  run.advance(50);
  assert.equal(run.explodedAt, null);
  assert.ok(largest(run.eta) < 10);
});

test("coarsen takes means and drops what does not fit", () => {
  const small = { nx: 5, ny: 3, west: 0, south: 0, spacing: 1 };
  const c = coarsen({ ...small, z: Float32Array.from({ length: 15 }, (_, k) => k) }, 2);
  assert.deepEqual([c.nx, c.ny, c.spacing], [2, 1, 2]);
  assert.deepEqual([...c.z], [(0 + 1 + 5 + 6) / 4, (2 + 3 + 7 + 8) / 4]);
});
