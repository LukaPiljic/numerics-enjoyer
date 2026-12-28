// The page: which of the seven steps is open, what the map shows, what the
// controls do. Entering a step ends the runs of the one before.
import { drawDoors } from "./doors.js";
import { buoysChart, chanceChart, checkChart, piecesChart, rangesChart } from "./charts.js";
import {
  PATCHES,
  createFitter,
  crestSamples,
  decodeRecords,
  quantile,
  randomFrom,
} from "./forecast.js";
import {
  buoysMark,
  circlesMark,
  createMap,
  greatCircle,
  hawaiiMark,
  landMark,
  outlineMark,
  patchesMark,
  pathMark,
  quakeMark,
} from "./map.js";
import { uplift } from "./source.js";
import { G, R, coarsen, stepLimit } from "./waves.js";

const STORY = { lat: 37.2, lon: 143.5, height: 5, length: 1, width: 0.5 };
const BUOYS = [
  [38.718, 148.698],
  [42.617, 152.583],
  [30.528, 152.123],
];
const HAWAII = [19.62, 203.489];
const HAWAII_POINT = 3; // its number in the records
const JAPAN = [37.2, 140]; // its name ends here, left of the star
const MINUTES = 660;
const PIECES = [1, 2, 4, 8, 16, 32, 64, 128, 256];
const NEAR_JAPAN = { west: 138, east: 155, south: 29.8, north: 43.2 }; // all buoys
const FIRST_HOUR = 60; // minutes of data in section 7
const LONGER = 90; // ... and for those who wait
// up to so many km/h as fast as ...
const SPEEDS = [
  [40, "a cyclist"],
  [130, "a car"],
  [350, "a fast train"],
  [700, "a propeller plane"],
  [Infinity, "an airliner"],
];
const STEPS = ["alarm", "speed", "ocean", "race", "break", "source", "sure"];
const HEALTHY = { stepFactor: 0.7, coarsen: 1 };

const $ = (id) => document.getElementById(id);
const calm = matchMedia("(prefers-reduced-motion: reduce)");

// a run rests while nobody can see it
let outOfSight = false;
const resting = () => document.hidden || outOfSight;

const state = {
  section: null,
  started: false,
  minutes: 0,
  tab: "hurry",
  switches: { ...HEALTHY, honest: true },
  revealed: false, // section 6: the real earthquake
  stillHour: 0, // section 1 without animation
  waited: FIRST_HOUR,
  choice: null, // section 7: "warn" or "wait"
};

/** One worker and its current run. Starting a run ends the one before. */
class Runner {
  constructor(floor) {
    this.id = 0;
    this.handlers = {};
    this.worker = new Worker(new URL("worker.js", import.meta.url), { type: "module" });
    this.worker.onmessage = ({ data }) => {
      if (data.id === this.id && this.running) {
        if (data.type === "done") this.running = false;
        this.handlers[data.type]?.(data);
      }
    };
    this.worker.onerror = withoutTheMap;
    this.worker.postMessage({ type: "load", floor });
  }
  start(options, handlers) {
    this.stop();
    this.id += 1;
    this.handlers = handlers;
    this.running = true;
    const run = { ...HEALTHY, quake: STORY, untilMinutes: MINUTES, ...options };
    // no animation if the reader prefers none: only the last picture
    if (calm.matches) Object.assign(run, { still: true, pace: undefined });
    this.worker.postMessage({ type: "start", id: this.id, ...run });
    if (resting()) this.tell("pause");
  }
  tell(type) {
    if (this.running) this.worker.postMessage({ type, id: this.id });
  }
  stop() {
    this.tell("stop");
    this.running = false;
  }
}

async function load() {
  const get = async (name) => {
    const reply = await fetch(new URL(`../data/${name}`, import.meta.url));
    if (!reply.ok) throw new Error(`${name}: ${reply.status}`);
    return reply;
  };
  const [sea, records, story, quakes, tohoku, facts] = await Promise.all([
    get("seafloor.bin").then((reply) => reply.arrayBuffer()),
    get("records.bin").then((reply) => reply.arrayBuffer()),
    get("story.bin").then((reply) => reply.arrayBuffer()),
    get("quakes.bin").then((reply) => reply.arrayBuffer()),
    get("tohoku.json").then((reply) => reply.json()),
    get("facts.json").then((reply) => reply.json()),
  ]);
  const grid = { nx: 720, ny: 268, west: 120, south: -5, spacing: 0.25 };
  // a file that arrives damaged must not become a wrong ocean
  if (sea.byteLength !== 2 * grid.nx * grid.ny) throw new RangeError("seafloor.bin is damaged");
  if (tohoku.length !== 3) throw new RangeError("tohoku.json is damaged");
  return {
    floor: { ...grid, z: Float32Array.from(new Int16Array(sea)) },
    patches: decodeRecords(records, 14, 6, MINUTES),
    story: decodeRecords(story, 1, 6, MINUTES)[0],
    quakes: decodeQuakes(quakes),
    tohoku,
    facts,
  };
}

function begin({ floor, patches, story, quakes, tohoku, facts }) {
  const floors = new Map([[1, floor]]);
  const floorOf = (k) => {
    if (!floors.has(k)) floors.set(k, coarsen(floor, k));
    return floors.get(k);
  };
  const raised = uplift(floor, STORY);
  const main = new Runner(floor);
  let second = null; // the broken run of section 5, started when first needed
  const map = createMap($("map"));
  const other = createMap($("map-broken"));
  const hawaiiArrival = firstArrival(story[HAWAII_POINT]);

  // --- the map card ---------------------------------------------------------

  const places = () => [landMark(JAPAN, "Japan"), buoysMark(BUOYS), hawaiiMark(HAWAII)];
  let spoken = null;

  function showClock(minutes) {
    state.minutes = minutes;
    const whole = Math.floor(minutes);
    const two = (n) => String(n).padStart(2, "0");
    $("clock").textContent = `${two(Math.floor(whole / 60))}:${two(whole % 60)}`;
    const arrived = minutes >= hawaiiArrival;
    $("status").textContent = arrived ? "Hawaii reached" : "on its way to Hawaii";
    // screen readers hear about the wave once per hour of ocean time
    const hour = Math.floor(minutes / 60);
    if (hour !== spoken) {
      spoken = hour;
      const where = arrived ? "The wave has reached Hawaii." : "It has not reached Hawaii yet.";
      $("map").setAttribute(
        "aria-label",
        `Map of the Pacific, ${hour} hour${hour === 1 ? "" : "s"} after the earthquake off Japan. ${where}`,
      );
    }
  }

  function showStart(marks = []) {
    map.draw({ floor, eta: raised, marks: [...marks, ...places(), quakeMark(STORY)] });
    showClock(0);
    $("status").textContent = "the earthquake";
  }

  /** Puts the frames of a run on a map. */
  const onto = (target, k, clock = false) => (frame) => {
    const marks = [...places(), quakeMark(STORY, { text: "" })];
    target.draw({ floor: floorOf(k), eta: frame.eta, marks });
    if (clock) showClock(frame.minutes);
  };

  const CARDS = {
    map: ["The Pacific", "live"],
    pair: ["The Pacific", "live"],
    ranges: ["The wave at Hawaii", "after 1 hour"],
    source: ["Off Japan", "seen by three buoys"],
    chance: ["The wave at Hawaii", "500 possible heights"],
  };
  function setCard(kind) {
    $("card").dataset.show = kind; // what is visible, see page.css
    const [title, note] = CARDS[kind];
    $("map-title").innerHTML = `${title} <span>· ${note}</span>`;
    map.redraw();
  }

  // --- 1. the alarm -----------------------------------------------------------

  let pulsing = 0;
  function pulse(time) {
    if (state.section !== "alarm" || state.started || calm.matches) return;
    const marks = [...places(), quakeMark(STORY, { pulse: (time / 1600) % 1 })];
    map.draw({ floor, eta: raised, marks });
    pulsing = requestAnimationFrame(pulse);
  }

  /** Without animation: the next of the stills at 2, 4, 6 and 8 hours. */
  function nextStill() {
    state.stillHour = state.stillHour >= 8 ? 0 : state.stillHour + 2;
    const hour = state.stillHour;
    $("start").textContent = hour === 8 ? "Start again" : "2 hours later";
    if (hour === 0) {
      main.stop();
      showStart();
      return;
    }
    $("status").textContent = "computing …";
    main.start({ untilMinutes: 60 * hour }, { frame: onto(map, 1, true) });
  }

  $("start").addEventListener("click", () => {
    $("start").classList.add("aside"); // it covered the middle of the map
    if (calm.matches) {
      nextStill();
      return;
    }
    state.started = true;
    cancelAnimationFrame(pulsing);
    $("start").textContent = "Start again";
    main.start({ pace: 40 }, { frame: onto(map, 1, true) });
  });

  // --- 2. how fast is a wave? -------------------------------------------------

  function showSpeed() {
    const depth = Number($("depth").value);
    const speed = Math.sqrt(G * depth); // m/s
    const kmh = speed * 3.6;
    const like =
      SPEEDS.find(([limit]) => kmh < limit)[1];
    $("depth-value").textContent = `${depth.toLocaleString("en")} m`;
    $("speed-value").textContent = `${kmh.toFixed(0)} km/h`;
    $("speed-like").textContent = like;
    const perHour = ((speed * 3600) / R) * (180 / Math.PI); // degrees of arc
    const count = Math.min(12, Math.floor(100 / perHour));
    const radii = Array.from({ length: count }, (_, k) => (k + 1) * perHour);
    if (state.section === "speed") {
      showStart([circlesMark(STORY, radii)]);
      $("status").textContent = "one circle per hour";
    }
  }
  $("depth").addEventListener("input", showSpeed);

  // --- 3. build an ocean --------------------------------------------------------

  const times = PIECES.map((n) => facts[`travel_time_${n}`].value);
  function showPieces() {
    const chosen = Number($("pieces").value);
    const n = PIECES[chosen];
    $("pieces-value").textContent = n === 1 ? "1 piece" : `${n} pieces`;
    $("pieces").setAttribute("aria-valuetext", $("pieces-value").textContent);
    $("travel-value").textContent = `${facts[`travel_time_${n}`].text} min`;
    piecesChart($("pieces-chart"), times, chosen);
    if (state.section === "ocean") {
      const cuts = Array.from({ length: n + 1 }, (_, k) => k / n);
      // a single piece is still a curve on the map
      const way = n < 16 ? null : greatCircle([STORY.lat, STORY.lon], HAWAII, cuts);
      const smooth = Array.from({ length: 129 }, (_, k) => k / 128);
      const line = greatCircle([STORY.lat, STORY.lon], HAWAII, smooth);
      const dots = greatCircle([STORY.lat, STORY.lon], HAWAII, cuts);
      showStart(way ? [pathMark(way)] : [pathMark(line), dotsOnly(dots)]);
      $("status").textContent = $("pieces-value").textContent;
    }
  }
  $("pieces").addEventListener("input", showPieces);

  // --- 4. race the wave -----------------------------------------------------------

  function race() {
    $("race-result").textContent = "Computing …";
    if (calm.matches) {
      // the only frame comes at the end: begin with the earthquake
      showStart();
      $("status").textContent = "computing …";
    }
    main.start(
      {},
      {
        frame: onto(map, 1, true),
        done: ({ seconds }) => {
          const faster = Math.round((MINUTES * 60) / seconds / 100) * 100;
          $("race-result").innerHTML =
            `<strong>11 hours of ocean in ${seconds.toFixed(1)} seconds</strong>, ` +
            `<span id="race-times">${faster.toLocaleString("en")}</span> times faster than the wave.`;
        },
      },
    );
  }
  $("race-again").addEventListener("click", race);

  // --- 5. break it ------------------------------------------------------------------

  const limit = stepLimit(floor);
  const fitter = createFitter(
    patches.map((patch) => patch.slice(0, 3)),
    story.slice(0, 3),
  );
  const truth = Math.max(...story[HAWAII_POINT]);
  const HONEST = { modelError: 0.2, priorSd: 2 };
  const atHawaii = patches.map((patch) => patch[HAWAII_POINT]);
  const crestsAfter = (minutes, options, n) =>
    crestSamples(atHawaii, fitter(minutes, options), randomFrom(1), n).sort();
  const rangeOf = (options, minutes = 60) => {
    const crests = crestsAfter(minutes, options, 2000);
    const [low, middle, high] = [0.05, 0.5, 0.95].map((q) => quantile(crests, q));
    return { low, middle, high };
  };
  const honest = rangeOf(HONEST);
  // trusting the model means trusting the data: twice the uplift is allowed beforehand
  const blind = rangeOf({ modelError: 0, priorSd: 4 });

  function showBreak() {
    const { tab, switches } = state;
    for (const button of document.querySelectorAll("#break .seg button")) {
      const on = button.dataset.tab === tab;
      button.setAttribute("aria-selected", String(on));
      button.tabIndex = on ? 0 : -1;
      for (const part of ["tab", "why"]) $(`${part}-${button.dataset.tab}`).hidden = !on;
    }
    $("factor").value = switches.stepFactor;
    $("factor-value").textContent = `${(switches.stepFactor * limit).toFixed(0)} s per step`;
    $("grid").value = Math.log2(switches.coarsen);
    const spacing = 0.25 * switches.coarsen;
    $("grid-value").textContent = `${spacing}° per cell`;
    $("grid").setAttribute("aria-valuetext", $("grid-value").textContent);
    for (const row of document.querySelectorAll("#grid-table tr")) {
      row.classList.toggle("on", Number(row.dataset.spacing) === spacing);
    }
    $("honest").checked = switches.honest;
    const range = switches.honest ? honest : blind;
    const inside = range.low <= truth && truth <= range.high;
    $("trust-result").innerHTML =
      `The forecast says <strong>${range.low.toFixed(2)} to ${range.high.toFixed(2)}\u00a0m</strong>. ` +
      `The true wave is ${truth.toFixed(2)}\u00a0m, ${inside ? "inside" : "outside"} the range.`;
    rangesChart(
      $("ranges"),
      [
        { key: "honest", name: "admits that the model has errors", ...honest, on: switches.honest },
        { key: "blind", name: "trusts the model", ...blind, on: !switches.honest },
      ],
      truth,
    );
    if (state.section === "break") runBreak();
  }

  function runBreak() {
    main.stop();
    second?.stop();
    $("message").textContent = "";
    if (state.tab === "trust") {
      setCard("ranges");
      return;
    }
    setCard("pair");
    second ??= new Runner(floor);
    const hurry = state.tab === "hurry";
    const run = hurry ? { untilMinutes: 360, pace: 60 } : { untilMinutes: 540, pace: 90 };
    const broken = hurry
      ? { stepFactor: state.switches.stepFactor }
      : { coarsen: state.switches.coarsen };
    const k = broken.coarsen ?? 1;
    if (calm.matches) {
      // the only frame comes at the end: begin with the earthquake
      showStart();
      const [grid, marks] = [floorOf(k), [...places(), quakeMark(STORY, { text: "" })]];
      other.draw({ floor: grid, eta: uplift(grid, STORY), marks });
      $("status").textContent = "computing …";
    }
    main.start(run, { frame: onto(map, 1, true) });
    second.start(
      { ...run, ...broken },
      {
        frame: onto(other, k),
        exploded: (last) => {
          $("message").textContent =
            `Exploded after ${last.minutes.toFixed(0)} minutes of ocean time.`;
        },
      },
    );
  }

  const tabs = [...document.querySelectorAll("#break .seg button")];
  tabs.forEach((button, k) => {
    button.addEventListener("click", () => {
      state.tab = button.dataset.tab;
      showBreak();
    });
    button.addEventListener("keydown", (event) => {
      const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
      if (!step) return;
      event.preventDefault();
      const next = tabs[(k + step + tabs.length) % tabs.length];
      next.focus();
      next.click();
    });
  });
  // the browser may have restored the controls, or the reader was faster than the data
  state.switches = {
    stepFactor: Number($("factor").value),
    coarsen: 2 ** Number($("grid").value),
    honest: $("honest").checked,
  };
  $("factor").addEventListener("input", () => {
    state.switches.stepFactor = Number($("factor").value);
    showBreak();
  });
  $("grid").addEventListener("input", () => {
    state.switches.coarsen = 2 ** Number($("grid").value);
    showBreak();
  });
  $("honest").addEventListener("change", () => {
    state.switches.honest = $("honest").checked;
    showBreak();
  });
  $("reset").addEventListener("click", () => {
    state.switches = { ...HEALTHY, honest: true };
    showBreak();
  });

  // --- 6. where did it start? -----------------------------------------------------------

  const still = new Float32Array(floor.z.length);
  const names = ["buoy 1", "buoy 2", "buoy 3"];

  function showSource() {
    const minutes = Number($("minutes").value);
    const fit = fitter(minutes, HONEST);
    $("minutes-value").textContent = `${minutes} minutes`;
    $("minutes").setAttribute("aria-valuetext", `${minutes} minutes`);
    const { low, high } = rangeOf(HONEST, minutes);
    $("source-range").innerHTML =
      `Highest wave at Hawaii: <strong>${low.toFixed(2)} to ${high.toFixed(2)}\u00a0m</strong>`;
    const fitted = names.map((_, s) =>
      Array.from({ length: 120 }, (_, m) =>
        patches.reduce((sum, patch, a) => sum + fit.mean[a] * patch[s][m], 0),
      ),
    );
    buoysChart(
      $("buoys"),
      names.map((name, s) => ({
        name,
        measured: Array.from(story[s].subarray(0, 120)),
        fitted: fitted[s],
      })),
      minutes,
    );
    $("reveal").textContent = state.revealed
      ? "Hide the real earthquake"
      : "Show the real earthquake";
    if (state.section !== "source") return;
    const sd = fit.mean.map((_, a) => Math.sqrt(fit.cov[a * PATCHES.length + a]));
    const marks = [patchesMark(PATCHES, fit.mean, sd), landMark(JAPAN, "Japan"), buoysMark(BUOYS)];
    if (state.revealed) marks.push(outlineMark(STORY));
    map.draw({ floor, eta: still, marks, area: NEAR_JAPAN });
    showClock(minutes);
    spoken = null; // the next section describes the map again
    $("status").textContent = state.revealed ? "outline: the real one" : "computed backwards";
    $("map").setAttribute(
      "aria-label",
      `Map of the sea off Japan. After ${minutes} minutes the strongest computed uplift is ` +
        `${Math.max(0, ...fit.mean).toFixed(1)} metres.`,
    );
  }
  $("minutes").addEventListener("input", showSource);
  $("reveal").addEventListener("click", () => {
    state.revealed = !state.revealed;
    showSource();
  });

  // --- 7. would you warn? ----------------------------------------------------------------

  const threshold = facts.threshold.value;
  const pilesUp = facts.threshold_coast.value / threshold; // Green's law
  const nearBuoys = patches.map((patch) => patch.slice(0, 3));
  const deck = shuffled(quakes.length); // another order on every visit
  let drawn = null; // the current earthquake and its fits

  function draw() {
    // the browser tests choose the earthquake themselves
    const k = Number($("sure").dataset.quake ?? deck[0]);
    deck.push(deck.shift());
    const fit = createFitter(nearBuoys, quakes[k].buoys, LONGER);
    drawn = { crest: quakes[k].crest, fit, heights: new Map() };
    Object.assign(state, { choice: null, waited: FIRST_HOUR });
  }

  function heightsAfter(minutes) {
    if (!drawn.heights.has(minutes)) {
      const crests = crestSamples(atHawaii, drawn.fit(minutes, HONEST), randomFrom(1), 500);
      drawn.heights.set(minutes, crests);
    }
    return drawn.heights.get(minutes);
  }

  function answer(warned, above, share, chance) {
    // compared as the reader sees them, in whole per cent
    const from = facts.warn_from.text;
    const worthIt = Math.round(100 * share) >= Math.round(100 * facts.warn_from.value);
    const why = `If a missed wave is ten times worse than a false alarm, a warning pays off from ${from} on.`;
    if (warned && above) return "You warned, and it was needed.";
    if (warned && worthIt) {
      return (
        "A false alarm. It was still the right decision: if a missed wave is ten times worse " +
        `than a false alarm, you should warn from a chance of ${from} on.`
      );
    }
    if (warned) {
      return `A false alarm. The chance was only ${chance}. ${why}`;
    }
    if (above) return `The wave came. The chance was ${chance}. How much risk is too much?`;
    if (worthIt) return `You were lucky. The chance was ${chance}.`;
    return `Well decided. The chance was only ${chance}. ${why}`;
  }

  function showSure() {
    const heights = heightsAfter(state.waited);
    const share = heights.filter((height) => height > threshold).length / heights.length;
    const chance = `${(100 * share).toFixed(0)} %`;
    $("chance-note").textContent = `After ${state.waited} minutes of data`;
    $("chance-value").textContent = chance;
    const decided = state.choice !== null;
    for (const id of ["warn", "wait", "longer"]) $(id).hidden = decided;
    if (state.waited === LONGER) $("longer").hidden = true;
    $("again").hidden = !decided;
    const real = drawn.crest;
    // a third decimal if two would hide on which side of the limit it is
    const digits = real.toFixed(2) === threshold.toFixed(2) ? 3 : 2;
    $("answer").replaceChildren();
    if (decided) {
      const verdict = document.createElement("strong");
      verdict.textContent = answer(state.choice === "warn", real > threshold, share, chance);
      $("answer").append(
        verdict,
        ` The true wave was ${real.toFixed(digits)}\u00a0m high out at sea, ` +
          `roughly ${(real * pilesUp).toFixed(2)}\u00a0m at the coast.`,
      );
    }
    chanceChart($("chance"), heights, threshold, decided ? real : null);
    if (state.section === "sure") setCard("chance");
  }
  const decide = (choice) => () => {
    state.choice = choice;
    showSure();
    $("again").focus({ preventScroll: true });
  };
  $("warn").addEventListener("click", decide("warn"));
  $("wait").addEventListener("click", decide("wait"));
  $("longer").addEventListener("click", () => {
    state.waited = LONGER;
    showSure();
    $("warn").focus({ preventScroll: true });
  });
  $("again").addEventListener("click", () => {
    draw();
    showSure();
    $("warn").focus({ preventScroll: true });
  });

  // --- 8. the check with real data ----------------------------------------------------------

  for (const curves of tohoku) checkChart($(`check-${curves.station}`), curves);

  drawDoors();

  // --- moving through the page ---------------------------------------------------------

  const sections = {
    alarm() {
      state.started = false;
      state.stillHour = 0;
      $("start").textContent = "Start the forecast";
      $("start").classList.remove("aside");
      showStart();
      pulsing = requestAnimationFrame(pulse);
    },
    speed: showSpeed,
    ocean: showPieces,
    race,
    break: showBreak,
    source() {
      setCard("source");
      showSource();
    },
    sure: showSure,
  };

  function enter(section) {
    if (section === state.section) return;
    if (state.section === "race" && main.running) $("race-result").textContent = "Stopped.";
    state.section = section;
    cancelAnimationFrame(pulsing);
    main.stop();
    second?.stop();
    if (!sections[section]) return;
    if (section !== "break") setCard("map");
    sections[section]();
  }

  /** Opens a step below the map and shows where the reader is. */
  function open(step) {
    const at = STEPS.indexOf(step);
    document.documentElement.dataset.step = step;
    STEPS.forEach((name, k) => $(name).classList.toggle("now", k === at));
    document.querySelectorAll(".rail li").forEach((item, k) => {
      item.classList.toggle("done", k < at);
      const link = item.querySelector("a");
      if (k === at) link.setAttribute("aria-current", "step");
      else link.removeAttribute("aria-current");
      if (k === at) $("step-now").textContent = `Step ${at + 1} of ${STEPS.length}: ${link.querySelector("span").textContent}`;
    });
    if (at === 0 && document.activeElement === $("back")) $("next").focus({ preventScroll: true });
    $("back").href = `#${STEPS[Math.max(0, at - 1)]}`;
    $("next").href = `#${STEPS[at + 1] ?? "check"}`; // after the last step: the real data
    enter(step);
  }

  /** Opens a step and brings the map to the top of the screen. */
  function go(step) {
    open(step);
    scrollTo({ top: document.querySelector(".story").offsetTop - 60 });
  }

  // links to a step: the numbers, Back and Next, the menu
  document.addEventListener("click", (event) => {
    const step = event.target.closest?.('a[href^="#"]')?.hash.slice(1);
    if (!STEPS.includes(step)) return;
    if (event.ctrlKey || event.metaKey || event.shiftKey) return; // a new tab
    event.preventDefault();
    if (location.hash !== `#${step}`) history.pushState(null, "", `#${step}`);
    go(step);
  });
  // the browser's own Back, and addresses typed by hand
  addEventListener("popstate", () => {
    const step = location.hash.slice(1);
    if (STEPS.includes(step)) go(step);
    else if (!step) open("alarm");
  });

  const rest = () => {
    for (const runner of [main, second]) runner?.tell(resting() ? "pause" : "resume");
  };
  document.addEventListener("visibilitychange", rest);
  new IntersectionObserver((entries) => {
    outOfSight = !entries.at(-1).isIntersecting; // a busy browser reports several at once
    rest();
  }).observe($("card"));
  const refresh = () => [map, other].forEach((one) => one.refreshTheme());
  new MutationObserver(refresh).observe(document.documentElement, {
    attributeFilter: ["data-theme"],
  });
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", refresh);
  // animation switched on or off: begin the section again
  calm.addEventListener("change", () => {
    const { section } = state;
    state.section = null;
    enter(section);
  });
  const resized = new ResizeObserver(() => [map, other].forEach((one) => one.redraw()));
  resized.observe($("map"));
  resized.observe($("map-broken"));
  // on phones the card covers the upper part: jumps have to stop below it, at
  // its largest, because it changes with the section
  const cover = { width: 0, height: 0 };
  new ResizeObserver(() => {
    const { offsetWidth: width, offsetHeight: height } = document.querySelector(".story-map");
    cover.height = width === cover.width ? Math.max(cover.height, height) : height;
    cover.width = width;
    document.documentElement.style.setProperty("--card", `${cover.height}px`);
  }).observe($("card"));
  // labels on the map need the font
  document.fonts?.ready.then(() => map.redraw());

  showSpeed();
  showPieces();
  showBreak();
  showSource();
  draw();
  showSure();

  const wanted = location.hash.slice(1);
  if (STEPS.includes(wanted)) go(wanted);
  else open("alarm");
  document.documentElement.dataset.ready = "";
  // Start was clicked while the page was loading (script in index.html)
  if ("early" in document.documentElement.dataset && state.section === "alarm") $("start").click();
}

/** Dots without the line between them. */
const dotsOnly = (places) => (pen) => {
  for (const place of places) pathMark([place])(pen);
};

/** Each earthquake is its highest wave at Hawaii and 90 minutes of three buoys. */
function decodeQuakes(buffer) {
  const size = 1 + 3 * LONGER;
  const stored = Float64Array.from(new Int16Array(buffer), (h) => h * 1e-4);
  if (!stored.length || stored.length % size) throw new RangeError("quakes.bin is damaged");
  return Array.from({ length: stored.length / size }, (_, k) => {
    const row = stored.subarray(k * size, (k + 1) * size);
    const buoys = [0, 1, 2].map((s) => row.subarray(1 + s * LONGER, 1 + (s + 1) * LONGER));
    return { crest: row[0], buoys };
  });
}

/** The numbers 0 to n - 1 in a random order. */
function shuffled(n) {
  const order = Array.from({ length: n }, (_, k) => k);
  for (let k = n - 1; k > 0; k--) {
    const other = Math.floor(Math.random() * (k + 1));
    [order[k], order[other]] = [order[other], order[k]];
  }
  return order;
}

function firstArrival(record) {
  const highest = record.reduce((most, height) => Math.max(most, Math.abs(height)), 0);
  return record.findIndex((height) => Math.abs(height) > 0.1 * highest);
}

/** No data or no worker: the text and a still picture remain. */
function withoutTheMap(error) {
  console.warn("The live map could not start.", error);
  document.documentElement.classList.remove("js");
}

load().then(begin).catch(withoutTheMap);
