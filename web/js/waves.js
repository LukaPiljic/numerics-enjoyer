// Long waves on the ocean, the same method as src/enjoyer/waves.py: heights in
// the cell centres, flows on the edges, each computed in turn from the other.
//
// A floor is {nx, ny, west, south, spacing, z}: z is a Float32Array with row 0
// in the south, west and south are the edges of the map in degrees.

export const G = 9.81; // m/s^2
export const R = 6.371e6; // m
export const MIN_DEPTH = 20; // m
const SPONGE_DEGREES = 3;
const SPONGE_STRENGTH = 0.12;
const EXPLODED = 1000; // m
const CHECK_EVERY = 10; // steps

const radians = (degrees) => (degrees * Math.PI) / 180;
export const latitude = (floor, j) => floor.south + (j + 0.5) * floor.spacing;
export const longitude = (floor, i) => floor.west + (i + 0.5) * floor.spacing;
const depthOf = (z) => (z < 0 ? Math.max(-z, MIN_DEPTH) : 0);

/** Means of k x k cells. Rows and columns left over are dropped. */
export function coarsen(floor, k) {
  const nx = Math.floor(floor.nx / k);
  const ny = Math.floor(floor.ny / k);
  const z = new Float32Array(nx * ny);
  for (let j = 0; j < ny; j++) {
    for (let i = 0; i < nx; i++) {
      let sum = 0;
      for (let b = 0; b < k; b++) {
        for (let a = 0; a < k; a++) sum += floor.z[(j * k + b) * floor.nx + i * k + a];
      }
      z[j * nx + i] = sum / (k * k);
    }
  }
  return { ...floor, nx, ny, spacing: floor.spacing * k, z };
}

/** Index of the cell that contains a place, for a place inside the map. */
export function cellAt(floor, lat, lon) {
  const j = Math.floor((lat - floor.south) / floor.spacing);
  const i = Math.floor((lon - floor.west) / floor.spacing);
  if (j < 0 || i < 0 || j >= floor.ny || i >= floor.nx) {
    throw new RangeError(`(${lat}, ${lon}) is outside the map`);
  }
  return j * floor.nx + i;
}

/** The largest stable time step in seconds. */
export function stepLimit(floor) {
  const dy = R * radians(floor.spacing);
  let largest = 0;
  for (let j = 0; j < floor.ny; j++) {
    const dx = dy * Math.cos(radians(latitude(floor, j)));
    const stretch = 1 / (dx * dx) + 1 / (dy * dy);
    for (let i = 0; i < floor.nx; i++) {
      largest = Math.max(largest, G * depthOf(floor.z[j * floor.nx + i]) * stretch);
    }
  }
  return 1 / Math.sqrt(largest);
}

/**
 * A simulation that starts from the raised surface eta0.
 *
 * points is a list of [latitude, longitude]; records holds one list of heights
 * per point, one entry per step. explodedAt is the time at which the heights
 * passed all reason; advance(count) does nothing once they pass the limit.
 */
export function createRun(floor, eta0, { stepFactor = 0.7, points = [], limit = EXPLODED } = {}) {
  const { nx, ny } = floor;
  const size = nx * ny;
  const dt = stepFactor * stepLimit(floor);
  const dy = R * radians(floor.spacing);

  // Zeros around the arrays instead of special cases in the loops: eta has one
  // more row in the north, u[k + 1] is the flow east of cell k and v[k + nx]
  // the flow north of it, so u[k] and v[k] are the flows west and south.
  const water = new Float32Array(size + nx);
  water.set(eta0);
  const eta = water.subarray(0, size);
  const u = new Float32Array(size + 1);
  const v = new Float32Array(size + nx);
  const au = new Float32Array(size);
  const av = new Float32Array(size);
  const bx = new Float32Array(ny);
  const by = new Float32Array(ny);
  const damping = new Float32Array(size);

  const width = Math.round(SPONGE_DEGREES / floor.spacing);
  for (let j = 0; j < ny; j++) {
    const cosLat = Math.cos(radians(latitude(floor, j)));
    const cosEdge = Math.cos(radians(latitude(floor, j + 0.5)));
    bx[j] = dt / (dy * cosLat);
    by[j] = dt / (dy * cosLat);
    for (let i = 0; i < nx; i++) {
      const k = j * nx + i;
      const here = depthOf(floor.z[k]);
      const east = i < nx - 1 ? depthOf(floor.z[k + 1]) : 0;
      const north = j < ny - 1 ? depthOf(floor.z[k + nx]) : 0;
      // no flow through an edge with land on either side
      au[k] = here && east ? (((G * dt) / (dy * cosLat)) * (here + east)) / 2 : 0;
      av[k] = here && north ? (((G * dt) / dy) * cosEdge * (here + north)) / 2 : 0;
      const distance = Math.min(i, nx - 1 - i, j, ny - 1 - j);
      const inward = Math.max(0, (width - distance) / width);
      damping[k] = 1 - SPONGE_STRENGTH * inward * inward;
    }
  }

  // A flow belongs to the middle between two heights: at rest at the start means
  // as much backwards half a step before it as forwards half a step after it.
  for (let k = 0; k < size; k++) {
    u[k + 1] = (au[k] * (water[k + 1] - water[k])) / 2;
    v[k + nx] = (av[k] * (water[k + nx] - water[k])) / 2;
  }

  const cells = points.map(([lat, lon]) => cellAt(floor, lat, lon));
  const run = {
    dt,
    eta,
    steps: 0,
    minutes: 0,
    explodedAt: null,
    over: false,
    records: cells.map((k) => [eta[k]]),
    advance,
  };

  function step() {
    for (let k = 0; k < size; k++) {
      u[k + 1] -= au[k] * (water[k + 1] - water[k]);
      v[k + nx] -= av[k] * (water[k + nx] - water[k]);
    }
    for (let j = 0, k = 0; j < ny; j++) {
      const b = bx[j];
      const c = by[j];
      for (const end = k + nx; k < end; k++) {
        water[k] = damping[k] * (water[k] + b * (u[k] - u[k + 1]) + c * (v[k] - v[k + nx]));
      }
    }
  }

  function advance(count) {
    for (let n = 0; n < count && !run.over; n++) {
      step();
      run.steps += 1;
      run.minutes = (run.steps * dt) / 60;
      for (let p = 0; p < cells.length; p++) run.records[p].push(eta[cells[p]]);
      if (run.steps % CHECK_EVERY === 0) {
        let highest = 0;
        let healthy = true;
        for (let k = 0; k < size; k++) {
          const height = Math.abs(eta[k]);
          if (height > highest) highest = height;
          else if (height !== height) healthy = false; // NaN
        }
        if (!healthy || highest >= EXPLODED) run.explodedAt ??= run.minutes;
        run.over = !healthy || highest >= limit;
      }
    }
  }
  return run;
}
