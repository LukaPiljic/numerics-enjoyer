// Reads tests/js/reference.json (written by enjoyer.export) back into arrays.
import { readFileSync } from "node:fs";

export const reference = JSON.parse(
  readFileSync(new URL("reference.json", import.meta.url), "utf8"),
);

function bytes(text) {
  return Uint8Array.from(Buffer.from(text, "base64")).buffer;
}
export const int16 = (text) => new Int16Array(bytes(text));
export const float32 = (text) => new Float32Array(bytes(text));

const { z_i2: z, ...grid } = reference.floor;
export const floor = { ...grid, z: Float32Array.from(int16(z)) };

export function largest(values) {
  let result = 0;
  for (const value of values) result = Math.max(result, Math.abs(value));
  return result;
}
