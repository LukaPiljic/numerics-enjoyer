// The SVG charts, in the colours of the page (classes in page.css).
const SVG = "http://www.w3.org/2000/svg";

function add(parent, name, attributes, text) {
  const element = document.createElementNS(SVG, name);
  for (const [key, value] of Object.entries(attributes)) element.setAttribute(key, value);
  if (text !== undefined) element.textContent = text;
  parent.append(element);
  return element;
}

const scale = (from, to, start, end) => (value) =>
  start + ((value - from) / (to - from)) * (end - start);

/** Minutes against the number of pieces (1, 2, 4 ...), one of them chosen. */
export function piecesChart(svg, minutes, chosen) {
  svg.replaceChildren();
  const [width, height] = [440, 170];
  svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
  const x = scale(0, minutes.length - 1, 48, width - 20);
  const low = Math.floor(Math.min(...minutes) / 20) * 20;
  const high = Math.ceil(Math.max(...minutes) / 20) * 20;
  const y = scale(low, high, height - 34, 14);
  for (let tick = low; tick <= high; tick += 20) {
    add(svg, "line", { class: "axis", x1: 48, x2: width - 20, y1: y(tick), y2: y(tick) });
    add(svg, "text", { class: "lbl", x: 40, y: y(tick) + 4, "text-anchor": "end" }, tick);
  }
  const points = minutes.map((value, k) => `${x(k)},${y(value)}`).join(" ");
  add(svg, "polyline", { class: "curve stable", points });
  minutes.forEach((value, k) => {
    const on = k === chosen;
    add(svg, "circle", { class: on ? "node on" : "node", cx: x(k), cy: y(value), r: on ? 6 : 3.4 });
    add(svg, "text", { class: "lbl", x: x(k), y: height - 12, "text-anchor": "middle" }, 2 ** k);
  });
}

/** Ranges as bars above each other, with the truth as a line through them.
 *  rows: {name, low, middle, high, on} in metres. */
export function rangesChart(svg, rows, truth) {
  svg.replaceChildren();
  const [width, height] = [440, 60 + 74 * rows.length];
  svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
  const x = scale(0, 0.5, 16, width - 16);
  const bottom = height - 30;
  for (let k = 0; k <= 5; k++) {
    const at = x(k / 10);
    add(svg, "line", { class: "axis", x1: at, x2: at, y1: 26, y2: bottom });
    const text = k === 5 ? "0.5 m" : (k / 10).toFixed(1);
    add(svg, "text", { class: "lbl", x: at, y: height - 10, "text-anchor": k === 5 ? "end" : "middle" }, text);
  }
  rows.forEach((row, k) => {
    const top = 34 + 74 * k;
    const group = add(svg, "g", { class: row.on ? "range on" : "range", "data-row": row.key });
    add(group, "rect", {
      class: row.low <= truth && truth <= row.high ? "bar good" : "bar bad",
      x: x(row.low),
      y: top + 22,
      width: x(row.high) - x(row.low),
      height: 22,
      rx: 6,
    });
    add(group, "line", { class: "middle", x1: x(row.middle), x2: x(row.middle), y1: top + 22, y2: top + 44 });
  });
  add(svg, "line", { class: "truth-line", x1: x(truth), x2: x(truth), y1: 24, y2: bottom });
  add(svg, "text", { class: "name", x: x(truth), y: 16, "text-anchor": "middle" }, "the true wave");
  // names last: their outline covers the line where they cross it
  rows.forEach((row, k) => add(svg, "text", { class: "name", x: 16, y: 46 + 74 * k }, row.name));
}

const line = (x, y, heights, first = 0) =>
  heights.map((h, k) => `${x(first + k).toFixed(1)},${y(h).toFixed(1)}`).join(" ");

/** The buoys below each other: measured up to now, computed for all minutes.
 *  buoys: {name, measured, fitted}, one height in metres per minute. */
export function buoysChart(svg, buoys, now) {
  svg.replaceChildren();
  const row = 78;
  const [width, height] = [440, row * buoys.length + 26];
  svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
  const minutes = buoys[0].fitted.length;
  const x = scale(0, minutes, 10, width - 12);
  const bottom = row * buoys.length;
  add(svg, "rect", { class: "past", x: x(0), y: 0, width: x(now) - x(0), height: bottom, rx: 4 });
  buoys.forEach(({ name, measured, fitted }, k) => {
    const y = scale(-0.9, 0.9, row * (k + 1), row * k);
    add(svg, "line", { class: "axis", x1: x(0), x2: x(minutes), y1: y(0), y2: y(0) });
    add(svg, "polyline", { class: "curve measured", points: line(x, y, measured.slice(0, now)) });
    add(svg, "polyline", { class: "curve computed", points: line(x, y, fitted) });
    add(svg, "text", { class: "lbl", x: width - 12, y: row * k + 14, "text-anchor": "end" }, name);
  });
  for (let tick = 0; tick <= minutes; tick += 30) {
    const anchor = tick === 0 ? "start" : tick === minutes ? "end" : "middle";
    const text = tick === minutes ? `${tick} min` : tick;
    add(svg, "text", { class: "lbl", x: x(tick), y: height - 8, "text-anchor": anchor }, text);
  }
}

/** Possible heights as a histogram, those above the limit in orange. truth is
 *  null as long as nobody may know it. */
export function chanceChart(svg, heights, limit, truth = null) {
  svg.replaceChildren();
  const [width, height] = [440, 236];
  const [size, bins] = [0.025, 32]; // metres, 0 to 0.8
  svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
  const x = scale(0, size * bins, 14, width - 14);
  const counts = new Array(bins).fill(0);
  for (const h of heights) counts[Math.max(0, Math.min(bins - 1, Math.floor(h / size)))] += 1;
  const y = scale(0, Math.max(...counts), height - 32, 34);
  counts.forEach((count, k) => {
    const above = (k + 0.5) * size > limit;
    add(svg, "rect", {
      class: above ? "bin above" : "bin",
      x: x(k * size) + 0.75,
      y: y(count),
      width: x(size) - x(0) - 1.5,
      height: y(0) - y(count),
    });
  });
  add(svg, "line", { class: "axis", x1: 14, x2: width - 14, y1: y(0), y2: y(0) });
  for (let k = 0; k <= 4; k++) {
    const anchor = k === 0 ? "start" : k === 4 ? "end" : "middle";
    const text = k === 4 ? "0.8 m" : (k / 5).toFixed(1);
    add(svg, "text", { class: "lbl", x: x(k / 5), y: height - 12, "text-anchor": anchor }, text);
  }
  if (truth === null) return;
  add(svg, "line", { class: "truth-line", x1: x(truth), x2: x(truth), y1: 22, y2: y(0) });
  add(svg, "text", { class: "name", x: x(truth), y: 15, "text-anchor": "middle" }, "the true wave");
}

/** Measured and computed heights at one buoy, with the 90 % range.
 *  curves: {from, measured, predicted, low, high}, from is the first minute. */
export function checkChart(svg, curves) {
  svg.replaceChildren();
  const [width, height] = [340, 210];
  svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
  const { from, measured, predicted, low, high } = curves;
  const to = from + measured.length;
  const x = scale(from, to, 48, width - 6);
  const y = scale(-0.32, 0.32, height - 26, 6);
  for (const tick of [-0.2, 0, 0.2]) {
    add(svg, "line", { class: "axis", x1: 48, x2: width - 6, y1: y(tick), y2: y(tick) });
    const text = tick === 0.2 ? "0.2 m" : tick === 0 ? "0" : "−0.2";
    add(svg, "text", { class: "lbl", x: 43, y: y(tick) + 4, "text-anchor": "end" }, text);
  }
  for (let hour = Math.ceil(from / 60); hour * 60 < to - 5; hour++) {
    add(svg, "text", { class: "lbl", x: x(hour * 60), y: height - 7, "text-anchor": "middle" }, `${hour} h`);
  }
  const back = high.map((h, k) => `${x(from + k).toFixed(1)},${y(h).toFixed(1)}`).reverse();
  add(svg, "polygon", { class: "band", points: `${line(x, y, low, from)} ${back.join(" ")}` });
  add(svg, "polyline", { class: "curve computed", points: line(x, y, predicted, from) });
  add(svg, "polyline", { class: "curve measured", points: line(x, y, measured, from) });
}
