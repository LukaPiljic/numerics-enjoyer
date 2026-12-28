// The browser's source fit against Python's.
import assert from "node:assert/strict";
import test from "node:test";

import {
  createFitter,
  crestSamples,
  decodeRecords,
  fitSource,
  inverse,
  quantile,
  randomFrom,
} from "../../web/js/forecast.js";
import { int16, largest, reference } from "./helpers.js";

const MINUTES = 660;
const patches = decodeRecords(int16(reference.patch_records_i2).buffer, 14, 4, MINUTES);
const [story] = decodeRecords(int16(reference.story_records_i2).buffer, 1, 4, MINUTES);
const buoys = story.slice(0, 3);
const hawaii = patches.map((patch) => patch[3]);
const OPTIONS = {
  honest: { modelError: 0.2, priorSd: 2 },
  overconfident: { modelError: 0, priorSd: 4 },
};
const fitter = createFitter(patches, buoys);

function assertClose(actual, expected, tolerance, what) {
  assert.equal(actual.length, expected.length);
  const scale = largest(expected);
  actual.forEach((value, k) => {
    assert.ok(Math.abs(value - expected[k]) < tolerance * scale, `${what}, entry ${k}`);
  });
}

for (const [name, expected] of Object.entries(reference.fits)) {
  const [kind, minutes] = name.split(" ");

  test(`same fit as Python: ${name} minutes`, () => {
    const fit = fitter(Number(minutes), OPTIONS[kind]);
    assertClose(fit.mean, expected.mean, 1e-6, "mean");
    assertClose(fit.cov, expected.cov, 1e-6, "covariance");
  });

  test(`same forecast as Python: ${name} minutes`, () => {
    const fit = fitter(Number(minutes), OPTIONS[kind]);
    const crests = crestSamples(hawaii, fit, randomFrom(1), 4000).sort();
    [0.05, 0.5, 0.95].forEach((q, k) => {
      const error = Math.abs(quantile(crests, q) - expected.quantiles[k]);
      assert.ok(error < 0.02, `${q}: off by ${error} m`);
    });
  });
}

test("a single fit equals one of the prepared fits", () => {
  const single = fitSource(patches, buoys, 60, OPTIONS.honest);
  assertClose(single.mean, fitter(60, OPTIONS.honest).mean, 1e-12, "mean");
});

test("the same seed gives the same samples", () => {
  const fit = fitter(60);
  const draw = (seed) => crestSamples(hawaii, fit, randomFrom(seed), 50);
  assert.deepEqual(draw(3), draw(3));
  assert.notDeepEqual(draw(3), draw(4));
});

test("the inverse is an inverse", () => {
  const A = Float64Array.of(4, 1, 0, 1, 3, 1, 0, 1, 2);
  const B = inverse(A, 3);
  for (let i = 0; i < 3; i++) {
    for (let j = 0; j < 3; j++) {
      let sum = 0;
      for (let k = 0; k < 3; k++) sum += A[i * 3 + k] * B[k * 3 + j];
      assert.ok(Math.abs(sum - (i === j)) < 1e-12);
    }
  }
});

test("quantile interpolates", () => {
  assert.equal(quantile([0, 1, 2, 3], 0.5), 1.5);
  assert.equal(quantile([0, 1, 2, 3], 1), 3);
});

test("wrong sizes and times are refused", () => {
  assert.throws(() => decodeRecords(new ArrayBuffer(10), 1, 1, 6), RangeError);
  assert.throws(() => fitter(0), RangeError);
  assert.throws(() => fitter(121), RangeError);
});

test("a refit with 500 samples takes less than 50 ms", () => {
  fitter(60);
  crestSamples(hawaii, fitter(60), randomFrom(1));
  const start = performance.now();
  crestSamples(hawaii, fitter(90), randomFrom(1));
  const elapsed = performance.now() - start;
  assert.ok(elapsed < 50, `${elapsed.toFixed(0)} ms`);
});
