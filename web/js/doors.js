// The pictures of the three projects at the end of the page. Each is a small
// computation of the kind that the project is about.
import { randomFrom } from "./forecast.js";

const SVG = "http://www.w3.org/2000/svg";
const [WIDTH, HEIGHT] = [320, 120];

function add(svg, name, attributes) {
  const element = document.createElementNS(SVG, name);
  for (const [key, value] of Object.entries(attributes)) element.setAttribute(key, value);
  svg.append(element);
}

const points = (list) => list.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(" ");

/** The error of (sin(1 + h) - sin(1)) / h for h from 1 down to 1e-15. */
function explorer(svg) {
  const steps = Array.from({ length: 91 }, (_, k) => 10 ** (-k / 6));
  const errors = steps.map((h) => {
    const slope = (Math.sin(1 + h) - Math.sin(1)) / h;
    return Math.log10(Math.abs(slope - Math.cos(1)) + 1e-11);
  });
  const x = (k) => 14 + (k * (WIDTH - 28)) / (steps.length - 1);
  const y = (error) => 12 + ((0 - error) * (HEIGHT - 24)) / 11;
  const best = errors.indexOf(Math.min(...errors));
  add(svg, "polyline", { class: "door-line", points: points(errors.map((e, k) => [x(k), y(e)])) });
  add(svg, "circle", { class: "door-dot", cx: x(best), cy: y(errors[best]), r: 5 });
}

/** A plate with two hot spots after a while, cell by cell. */
function simulator(svg) {
  const [nx, ny] = [32, 12];
  const hot = (i, j) => Math.hypot(i - 9, j - 6) < 3.4 || Math.hypot(i - 22, j - 5) < 2.6;
  let heat = Array.from({ length: nx * ny }, (_, k) => (hot(k % nx, Math.floor(k / nx)) ? 1 : 0));
  for (let step = 0; step < 9; step++) {
    const at = (i, j) => (i < 0 || j < 0 || i >= nx || j >= ny ? 0 : heat[j * nx + i]);
    heat = heat.map((h, k) => {
      const [i, j] = [k % nx, Math.floor(k / nx)];
      return h + 0.2 * (at(i - 1, j) + at(i + 1, j) + at(i, j - 1) + at(i, j + 1) - 4 * h);
    });
  }
  const size = WIDTH / nx;
  heat.forEach((h, k) => {
    const [i, j] = [k % nx, Math.floor(k / nx)];
    const box = { x: i * size + 0.5, y: j * size + 0.5, width: size - 1, height: size - 1, rx: 1.5 };
    add(svg, "rect", { class: "door-cold", ...box });
    if (h > 0.02) add(svg, "rect", { class: "door-hot", ...box, opacity: Math.min(1, h * 1.2).toFixed(2) });
  });
}

/** A walk that is known up to now, and where 200 others would go from there. */
function predictor(svg) {
  const random = randomFrom(4);
  const jump = () => 14 * (random() + random() + random() - 1.5);
  const [known, all] = [22, 46];
  const past = [0];
  while (past.length < known) past.push(0.9 * past.at(-1) + jump());
  const walks = Array.from({ length: 200 }, () => {
    const walk = [past.at(-1)];
    while (walk.length <= all - known) walk.push(0.97 * walk.at(-1) + jump());
    return walk;
  });
  const x = (k) => 10 + (k * (WIDTH - 20)) / (all - 1);
  const y = (h) => HEIGHT / 2 - h * 1.05;
  const at = (k, share) => walks.map((walk) => walk[k]).sort((a, b) => a - b)[Math.floor(share * 199)];
  const ahead = Array.from({ length: all - known + 1 }, (_, k) => k);
  for (const [low, high] of [[0.05, 0.95], [0.25, 0.75]]) {
    const upper = ahead.map((k) => [x(known - 1 + k), y(at(k, high))]);
    const lower = ahead.map((k) => [x(known - 1 + k), y(at(k, low))]);
    add(svg, "polygon", { class: "door-range", points: points([...upper, ...lower.reverse()]) });
  }
  const middle = ahead.map((k) => [x(known - 1 + k), y(at(k, 0.5))]);
  add(svg, "polyline", { class: "door-line", points: points(middle) });
  add(svg, "polyline", { class: "door-known", points: points(past.map((h, k) => [x(k), y(h)])) });
  add(svg, "circle", { class: "door-dot", cx: x(known - 1), cy: y(past.at(-1)), r: 5 });
}

export function drawDoors() {
  for (const [name, draw] of Object.entries({ explorer, simulator, predictor })) {
    const svg = document.getElementById(`door-${name}`);
    svg.replaceChildren();
    svg.setAttribute("viewBox", `0 0 ${WIDTH} ${HEIGHT}`);
    draw(svg);
  }
}
