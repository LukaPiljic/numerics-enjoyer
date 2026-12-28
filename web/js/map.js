// Draws the ocean: the water as colours, the land, and marks on top.

const RANGE = 0.4; // metres that get the full colour
const SHADES = 512;
const LEVELS = 16; // of the depth of the sea
const DEEPEST = 6500; // metres, the darkest level
// the part of the map that is shown: Japan to America, around 28 N. How much
// fits from south to north follows from the shape of the canvas.
const WEST = 128;
const EAST = 245;
const MIDDLE = 28.5;
const [SOUTH, NORTH] = [-5, 62]; // the sea floor ends here
const KEEP = 210; // a narrow map loses America, but never Hawaii
const STRETCH = 1 / Math.cos((30 * Math.PI) / 180); // true shapes at 30 N

const radians = (degrees) => (degrees * Math.PI) / 180;

/** The colours of the page as [r, g, b]. light-dark() is only resolved in a
 *  computed colour, so an element has to wear each of them once. */
export function readTheme(element) {
  const probe = element.ownerDocument.createElement("i");
  probe.hidden = true;
  element.append(probe);
  const theme = {};
  for (const name of ["bg", "fg", "accent", "shallow", "deep", "crest", "trough", "land"]) {
    probe.style.color = `var(--${name})`;
    theme[name] = getComputedStyle(probe).color.match(/[\d.]+/g).slice(0, 3).map(Number);
  }
  probe.remove();
  return theme;
}

const css = ([r, g, b], alpha = 1) => `rgb(${r} ${g} ${b} / ${alpha})`;
const mix = (a, b, t) => a.map((value, k) => value + (b[k] - value) * t);
const pack = ([r, g, b]) =>
  ((255 << 24) | (Math.round(b) << 16) | (Math.round(g) << 8) | Math.round(r)) >>> 0;

/** A map on a canvas. draw() remembers what it drew, redraw() repeats it. */
export function createMap(canvas) {
  const context = canvas.getContext("2d");
  const sheet = document.createElement("canvas"); // one pixel per cell
  const ink = sheet.getContext("2d");
  let image = null;
  let theme = readTheme(canvas.parentElement);
  let shades = makeShades(theme);
  let last = null;
  let painted = {}; // the water on the sheet; every frame of a run is a new array

  function view() {
    const width = canvas.clientWidth;
    const height = canvas.clientHeight;
    if (last?.area) {
      // a part of the map, as large as it fits
      const { west, east, south, north } = last.area;
      const scale = Math.min(width / (east - west), height / ((north - south) * STRETCH));
      const half = height / (scale * STRETCH) / 2;
      const middle = (south + north) / 2;
      const left = (west + east) / 2 - width / scale / 2;
      return { width, height, scale, west: left, south: middle - half, north: middle + half };
    }
    // pixels per degree of longitude: the sea fills the whole canvas
    const fills = Math.max(width / (EAST - WEST), height / ((NORTH - SOUTH) * STRETCH));
    const scale = Math.min(fills, width / (KEEP - WEST));
    const half = height / (scale * STRETCH) / 2;
    const middle = Math.max(SOUTH + half, Math.min(MIDDLE, NORTH - half));
    return { width, height, scale, west: WEST, south: middle - half, north: middle + half };
  }

  /** Pixels of a place. */
  function project(lat, lon, v = view()) {
    return [(lon - v.west) * v.scale, (v.north - lat) * v.scale * STRETCH];
  }

  function draw(scene) {
    last = scene;
    const v = view();
    if (!v.width || !v.height) return;
    const ratio = Math.min(devicePixelRatio || 1, 2);
    if (canvas.width !== Math.round(v.width * ratio)) canvas.width = Math.round(v.width * ratio);
    if (canvas.height !== Math.round(v.height * ratio)) {
      canvas.height = Math.round(v.height * ratio);
    }
    context.setTransform(ratio, 0, 0, ratio, 0, 0);
    if (painted.eta !== scene.eta || painted.floor !== scene.floor || painted.shades !== shades) {
      paintWater(scene.floor, scene.eta);
      painted = { eta: scene.eta, floor: scene.floor, shades };
    }
    const { floor } = scene;
    const top = floor.south + floor.ny * floor.spacing;
    const [x, y] = project(top, floor.west, v);
    context.fillStyle = css(theme.deep);
    context.fillRect(0, 0, v.width, v.height);
    // coarse grids keep their visible cells
    context.imageSmoothingEnabled = floor.spacing <= 0.25;
    context.drawImage(
      sheet,
      x,
      y,
      floor.nx * floor.spacing * v.scale,
      floor.ny * floor.spacing * v.scale * STRETCH,
    );
    for (const mark of scene.marks ?? []) mark({ context, project: (a, b) => project(a, b, v), view: v, theme, css });
  }

  function paintWater(floor, eta) {
    const { nx, ny, z } = floor;
    if (sheet.width !== nx || sheet.height !== ny || !image) {
      sheet.width = nx;
      sheet.height = ny;
      image = ink.createImageData(nx, ny);
    }
    const pixels = new Uint32Array(image.data.buffer);
    const scale = SHADES / RANGE;
    for (let j = 0; j < ny; j++) {
      let to = (ny - 1 - j) * nx; // row 0 is the south, the picture starts north
      for (let k = j * nx; k < (j + 1) * nx; k++, to++) {
        if (z[k] >= 0) {
          pixels[to] = shades.land;
          continue;
        }
        const height = eta[k];
        const shade = Math.min(SHADES - 1, Math.abs(height) * scale) | 0; // NaN gives 0
        const level = Math.min(LEVELS - 1, (-z[k] / DEEPEST) * LEVELS) | 0;
        pixels[to] = (height > 0 ? shades.up : shades.down)[level * SHADES + shade];
      }
    }
    ink.putImageData(image, 0, 0);
  }

  return {
    canvas,
    draw,
    redraw: () => last && draw(last),
    refreshTheme() {
      theme = readTheme(canvas.parentElement);
      shades = makeShades(theme);
      if (last) draw(last);
    },
  };
}

function makeShades(theme) {
  // for every level of depth from the calm sea to the full colour; the square
  // root keeps a wave visible that has become low
  const ramp = (colour) =>
    Uint32Array.from({ length: LEVELS * SHADES }, (_, k) => {
      const sea = mix(theme.shallow, theme.deep, Math.floor(k / SHADES) / (LEVELS - 1));
      return pack(mix(sea, colour, Math.sqrt((k % SHADES) / (SHADES - 1))));
    });
  return { up: ramp(theme.crest), down: ramp(theme.trough), land: pack(theme.land) };
}

// --- marks ------------------------------------------------------------------
// Each function returns a mark: something that draws itself on the map.

const LABEL = '500 13px "Inter", system-ui, sans-serif';

/** gap is the distance to the mark: the text changes sides if there is no room. */
function label({ context, view, theme, css: colour }, text, x, y, gap = 0) {
  context.font = LABEL;
  const width = context.measureText(text).width;
  const right = x + width + 6 > view.width;
  const left = Math.max(6, right && gap ? x - width - 2 * gap : Math.min(x, view.width - width - 6));
  const base = Math.max(16, Math.min(y, view.height - 8));
  context.lineWidth = 4;
  context.lineJoin = "round";
  context.strokeStyle = colour(theme.bg, 0.85);
  context.strokeText(text, left, base);
  context.fillStyle = colour(theme.fg);
  context.fillText(text, left, base);
}

/** A star, with a ring around it that grows with pulse (0 to 1). */
export const quakeMark = ({ lat, lon }, { pulse = null, text = "Earthquake" } = {}) => (pen) => {
  const { context, project, theme, css: colour } = pen;
  const [x, y] = project(lat, lon);
  if (pulse !== null) {
    context.beginPath();
    context.arc(x, y, 8 + 26 * pulse, 0, 2 * Math.PI);
    context.strokeStyle = colour(theme.crest, 1 - pulse);
    context.lineWidth = 2.5;
    context.stroke();
  }
  context.beginPath();
  for (let k = 0; k < 10; k++) {
    const radius = k % 2 ? 3.4 : 8;
    const angle = (k * Math.PI) / 5 - Math.PI / 2;
    context.lineTo(x + radius * Math.cos(angle), y + radius * Math.sin(angle));
  }
  context.closePath();
  context.fillStyle = colour(theme.fg);
  context.strokeStyle = colour(theme.bg);
  context.lineWidth = 3;
  context.stroke();
  context.fill();
  if (text) label(pen, text, x - 22, y + 27);
};

/** The buoys as dots. Where there is room each has its name, else one name for all. */
export const buoysMark = (places) => (pen) => {
  const points = places.map(([lat, lon]) => pen.project(lat, lon));
  for (const [x, y] of points) dot(pen, x, y);
  if (pen.view.scale > 6) {
    points.forEach(([x, y], k) => label(pen, `buoy ${k + 1}`, x + 9, y + 5, 9));
  } else {
    const [x, y] = points.reduce((north, point) => (point[1] < north[1] ? point : north));
    label(pen, `${places.length} buoys`, x + 8, y - 1, 8);
  }
};

function dot({ context, theme, css: colour }, x, y) {
  context.beginPath();
  context.arc(x, y, 3.2, 0, 2 * Math.PI);
  context.fillStyle = colour(theme.fg);
  context.strokeStyle = colour(theme.bg);
  context.lineWidth = 2;
  context.stroke();
  context.fill();
}

export const hawaiiMark = ([lat, lon], text = "Hawaii") => (pen) => {
  const { context, project, theme, css: colour } = pen;
  const [x, y] = project(lat, lon);
  for (const [style, width] of [[colour(theme.bg), 5], [colour(theme.fg), 2]]) {
    context.beginPath();
    context.arc(x, y, 7, 0, 2 * Math.PI);
    context.strokeStyle = style;
    context.lineWidth = width;
    context.stroke();
  }
  if (text) label(pen, text, x + 13, y + 5, 13);
};

/** The name of a country, written to the left of the given place, or higher up
 *  if the map is too narrow for it there. */
export const landMark = ([lat, lon], text) => (pen) => {
  const [x, y] = pen.project(lat, lon);
  pen.context.font = LABEL;
  const left = x - pen.context.measureText(text).width;
  label(pen, text, left, left < 6 ? y - 20 : y + 5);
};

/** The patches of a fit: colour for the uplift, a thick edge for doubt.
 *  places are [latitude, longitude], mean and sd are metres. */
export const patchesMark = (places, mean, sd) => ({ context, project, theme, css: colour }) => {
  places.forEach(([lat, lon], k) => {
    const [x0, y0] = project(lat + 0.5, lon - 0.6);
    const [x1, y1] = project(lat - 0.5, lon + 0.6);
    const edge = (0.03 + 0.08 * sd[k]) * (x1 - x0);
    const strength = Math.min(1, Math.abs(mean[k]) / 4);
    context.fillStyle = colour(theme.bg, 0.6);
    context.fillRect(x0, y0, x1 - x0, y1 - y0);
    context.fillStyle = colour(mean[k] > 0 ? theme.crest : theme.trough, strength);
    context.fillRect(x0, y0, x1 - x0, y1 - y0);
    context.strokeStyle = colour(theme.fg, 0.75);
    context.lineWidth = edge;
    // inside the square, so that neighbours stay apart
    context.strokeRect(x0 + edge / 2, y0 + edge / 2, x1 - x0 - edge, y1 - y0 - edge);
  });
};

/** Where the sea floor really rose: the outline of an uplift. */
export const outlineMark = ({ lat, lon, length, width }) => ({ context, project, theme, css: colour }) => {
  const [x, y] = project(lat, lon);
  const [right] = project(lat, lon + width / Math.cos(radians(lat)));
  const [, top] = project(lat + length, lon);
  for (const [style, line] of [[colour(theme.bg), 7], [colour(theme.fg), 3]]) {
    context.beginPath();
    context.ellipse(x, y, right - x, y - top, 0, 0, 2 * Math.PI);
    context.strokeStyle = style;
    context.lineWidth = line;
    context.stroke();
  }
};

/** Circles around a place, given as radii in degrees of arc. */
export const circlesMark = ({ lat, lon }, radii) => (pen) => {
  const { context, project, theme, css: colour } = pen;
  const phi = radians(lat);
  context.strokeStyle = colour(theme.accent, 0.85);
  context.lineWidth = 1.6;
  for (const radius of radii) {
    const r = radians(radius);
    context.beginPath();
    for (let k = 0; k <= 180; k++) {
      const heading = (k * Math.PI) / 90;
      const there = Math.asin(
        Math.sin(phi) * Math.cos(r) + Math.cos(phi) * Math.sin(r) * Math.cos(heading),
      );
      const turn = Math.atan2(
        Math.sin(heading) * Math.sin(r) * Math.cos(phi),
        Math.cos(r) - Math.sin(phi) * Math.sin(there),
      );
      context.lineTo(...project((there * 180) / Math.PI, lon + (turn * 180) / Math.PI));
    }
    context.stroke();
  }
};

/** The way through the given places, cut into pieces at every one of them. */
export const pathMark = (places) => ({ context, project, theme, css: colour }) => {
  const line = (style, width) => {
    context.beginPath();
    for (const place of places) context.lineTo(...project(...place));
    context.strokeStyle = style;
    context.lineWidth = width;
    context.lineJoin = "round";
    context.stroke();
  };
  line(colour(theme.bg), 6);
  line(colour(theme.accent), 3);
  if (places.length > 70) return; // the cuts would touch each other
  for (const place of places) {
    context.beginPath();
    context.arc(...project(...place), places.length > 40 ? 2 : 3.6, 0, 2 * Math.PI);
    context.fillStyle = colour(theme.bg);
    context.strokeStyle = colour(theme.accent);
    context.lineWidth = 2;
    context.fill();
    context.stroke();
  }
};

/** Places along the shortest way, at the given shares (0 to 1) of it. */
export function greatCircle([lat0, lon0], [lat1, lon1], shares) {
  const unit = (lat, lon) => [
    Math.cos(radians(lat)) * Math.cos(radians(lon)),
    Math.cos(radians(lat)) * Math.sin(radians(lon)),
    Math.sin(radians(lat)),
  ];
  const a = unit(lat0, lon0);
  const b = unit(lat1, lon1);
  const angle = Math.acos(a[0] * b[0] + a[1] * b[1] + a[2] * b[2]);
  return shares.map((t) => {
    const p = a.map(
      (value, k) =>
        (Math.sin((1 - t) * angle) * value + Math.sin(t * angle) * b[k]) / Math.sin(angle),
    );
    const lon = (Math.atan2(p[1], p[0]) * 180) / Math.PI;
    return [(Math.asin(p[2]) * 180) / Math.PI, (lon + 360) % 360];
  });
}
