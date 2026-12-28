// From three buoys to a forecast with an error bar, the same method as
// src/enjoyer/forecast.py: the earthquake is a sum of 14 patches with known
// waves, fitted by Bayesian least squares.
//
// Matrices are Float64Arrays, row by row. records[a][p] is what patch a does at
// point p, one height per minute.

const CORRELATED_MINUTES = 5;
const PRIOR_LENGTH = 1.5; // degrees
const COS_LAT = 0.79;
const UNIT = 1e-4; // metres per stored step

// two rows along the trench, each from south to north: [latitude, longitude]
export const PATCHES = [142.4, 143.6].flatMap((lon) =>
  Array.from({ length: 7 }, (_, k) => [35.2 + k, lon]),
);

/** Stored int16 heights as metres: result[patch][point] holds the minutes. */
export function decodeRecords(buffer, patches, points, minutes) {
  const stored = new Int16Array(buffer);
  if (stored.length !== patches * points * minutes) {
    throw new RangeError(`${stored.length} numbers, not ${patches * points * minutes}`);
  }
  return Array.from({ length: patches }, (_, a) =>
    Array.from({ length: points }, (_, p) => {
      const from = (a * points + p) * minutes;
      return Float64Array.from(stored.subarray(from, from + minutes), (h) => h * UNIT);
    }),
  );
}

/** Lower triangular L with L L^T = A, for a symmetric positive definite A. */
export function cholesky(A, n) {
  const L = new Float64Array(n * n);
  for (let i = 0; i < n; i++) {
    for (let j = 0; j <= i; j++) {
      let sum = A[i * n + j];
      for (let k = 0; k < j; k++) sum -= L[i * n + k] * L[j * n + k];
      if (i !== j) L[i * n + j] = sum / L[j * n + j];
      else if (sum > 0) L[i * n + i] = Math.sqrt(sum);
      else throw new RangeError("the matrix is not positive definite");
    }
  }
  return L;
}

/** The inverse of a symmetric positive definite matrix. */
export function inverse(A, n) {
  const L = cholesky(A, n);
  const M = new Float64Array(n * n); // the inverse of L
  for (let j = 0; j < n; j++) {
    M[j * n + j] = 1 / L[j * n + j];
    for (let i = j + 1; i < n; i++) {
      let sum = 0;
      for (let k = j; k < i; k++) sum -= L[i * n + k] * M[k * n + j];
      M[i * n + j] = sum / L[i * n + i];
    }
  }
  const result = new Float64Array(n * n);
  for (let i = 0; i < n; i++) {
    for (let j = 0; j <= i; j++) {
      let sum = 0;
      for (let k = i; k < n; k++) sum += M[k * n + i] * M[k * n + j];
      result[i * n + j] = result[j * n + i] = sum;
    }
  }
  return result;
}

function priorPrecision(priorSd) {
  const n = PATCHES.length;
  const C = new Float64Array(n * n);
  PATCHES.forEach(([lat, lon], i) => {
    PATCHES.forEach(([otherLat, otherLon], j) => {
      const y = (lat - otherLat) / PRIOR_LENGTH;
      const x = COS_LAT * (lon - otherLon);
      C[i * n + j] = priorSd ** 2 * Math.exp(-(y * y + x * x) / 2);
    });
  });
  return inverse(C, n);
}

/**
 * Prepares fits of the same data for any number of minutes.
 *
 * patches[a][s] and data[s] are heights at the stations. The sums over the
 * minutes are added up once and kept, per station because each station's
 * weight changes with the data. Returns fit(minutes, options) with the result
 * {mean, cov}.
 */
export function createFitter(patches, data, maxMinutes = 120) {
  const n = patches.length;
  const sums = data.map((heights, s) => {
    // entry m holds the sums over the minutes before m
    const squares = new Float64Array((maxMinutes + 1) * n * n);
    const products = new Float64Array((maxMinutes + 1) * n);
    const highest = new Float64Array(maxMinutes + 1);
    for (let m = 0; m < maxMinutes; m++) {
      const [from, to] = [m * n * n, (m + 1) * n * n];
      for (let a = 0; a < n; a++) {
        const wave = patches[a][s][m];
        products[(m + 1) * n + a] = products[m * n + a] + wave * heights[m];
        for (let b = 0; b < n; b++) {
          squares[to + a * n + b] = squares[from + a * n + b] + wave * patches[b][s][m];
        }
      }
      highest[m + 1] = Math.max(highest[m], Math.abs(heights[m]));
    }
    return { squares, products, highest };
  });

  return function fit(minutes, { noise = 0.03, modelError = 0.2, priorSd = 2 } = {}) {
    if (!(minutes >= 1 && minutes <= maxMinutes)) {
      throw new RangeError(`minutes must be between 1 and ${maxMinutes}, not ${minutes}`);
    }
    const precision = priorPrecision(priorSd);
    const right = new Float64Array(n);
    for (const { squares, products, highest } of sums) {
      const variance = noise ** 2 + (modelError * highest[minutes]) ** 2;
      const weight = 1 / (CORRELATED_MINUTES * variance);
      for (let k = 0; k < n * n; k++) precision[k] += weight * squares[minutes * n * n + k];
      for (let a = 0; a < n; a++) right[a] += weight * products[minutes * n + a];
    }
    const cov = inverse(precision, n);
    const mean = new Float64Array(n);
    for (let a = 0; a < n; a++) {
      for (let b = 0; b < n; b++) mean[a] += cov[a * n + b] * right[b];
    }
    return { mean, cov };
  };
}

/** A single fit. For a slider use createFitter. */
export function fitSource(patches, data, minutes, options) {
  return createFitter(patches, data, minutes)(minutes, options);
}

/** The highest wave at a place for each of n sources drawn from the fit.
 *  patchesAtTarget[a] is what patch a does there. */
export function crestSamples(patchesAtTarget, fit, random, n = 500) {
  const size = fit.mean.length;
  const L = cholesky(fit.cov, size);
  const minutes = patchesAtTarget[0].length;
  const z = new Float64Array(size);
  const wave = new Float64Array(minutes);
  // before the first wave arrives all heights are exactly 0: skip these minutes
  let first = 0;
  while (first < minutes && patchesAtTarget.every((patch) => patch[first] === 0)) first++;
  return Float64Array.from({ length: n }, () => {
    for (let a = 0; a < size; a++) z[a] = normal(random);
    wave.fill(0);
    for (let a = 0; a < size; a++) {
      let height = fit.mean[a];
      for (let b = 0; b <= a; b++) height += L[a * size + b] * z[b];
      const patch = patchesAtTarget[a];
      for (let m = first; m < minutes; m++) wave[m] += height * patch[m];
    }
    let crest = first > 0 ? 0 : -Infinity;
    for (let m = first; m < minutes; m++) if (wave[m] > crest) crest = wave[m];
    return crest;
  });
}

/** The q quantile of sorted numbers, linear between neighbours. */
export function quantile(sorted, q) {
  const at = q * (sorted.length - 1);
  const k = Math.min(Math.floor(at), sorted.length - 2);
  return sorted[k] + (at - k) * (sorted[k + 1] - sorted[k]);
}

/** Random numbers between 0 and 1 that are the same on every visit (mulberry32). */
export function randomFrom(seed) {
  let state = seed >>> 0;
  return () => {
    state = (state + 0x6d2b79f5) >>> 0;
    let t = state;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function normal(random) {
  return Math.sqrt(-2 * Math.log(1 - random())) * Math.cos(2 * Math.PI * random());
}
