// How an earthquake lifts the sea floor, the same as src/enjoyer/source.py.
import { latitude, longitude } from "./waves.js";

const SINKING = 0.25;
const SINKING_WEST = 1.3; // degrees

/** The uplift in metres: a rise at the trench, a smaller fall on the land side.
 *  quake is {lat, lon, height, length, width}, sizes in degrees. */
export function uplift(floor, quake) {
  const eta = new Float32Array(floor.nx * floor.ny);
  const cosLat = Math.cos((quake.lat * Math.PI) / 180);
  const hill = (lat, lon, centre) => {
    const y = (lat - quake.lat) / quake.length;
    const x = ((lon - centre) * cosLat) / quake.width;
    return Math.exp(-(x * x + y * y));
  };
  for (let j = 0; j < floor.ny; j++) {
    const lat = latitude(floor, j);
    for (let i = 0; i < floor.nx; i++) {
      const k = j * floor.nx + i;
      if (floor.z[k] >= 0) continue;
      const lon = longitude(floor, i);
      const rise = hill(lat, lon, quake.lon);
      const fall = hill(lat, lon, quake.lon - SINKING_WEST);
      eta[k] = quake.height * (rise - SINKING * fall);
    }
  }
  return eta;
}
