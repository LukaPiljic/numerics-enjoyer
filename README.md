# Numerics Enjoyer

> A wave is coming. How high will it be? Forecast a tsunami in your browser,
> ruin the forecast with one careless decision, and find out how sure you can be.

## ▶ [Open the page: lukapiljic.github.io/numerics-enjoyer](https://lukapiljic.github.io/numerics-enjoyer/)

Nothing to install, it runs in your browser.

[![A tsunami crosses the Pacific, computed live in the browser](docs/page.webp)](https://lukapiljic.github.io/numerics-enjoyer/)

*The earthquake is invented, the ocean is real. The wave on the map is computed
live on your own device.*

This page explains numerics. It is a teaching model, not a forecast service.

## The projects behind it

This page is only the cover. The methods behind it are built from the ground up
in three larger projects:

- **[Numerics Explorer](https://lukapiljic.github.io/numerics-explorer/)**: why
  computers calculate wrongly, and when it matters
- **[Numerics Simulator](https://lukapiljic.github.io/numerics-simulator/)**: how
  a law of nature becomes a simulation
- **Numerics Predictor**: how sure a prediction can be (coming soon)

## What you can do

| Step | Question | What you try |
|---|---|---|
| 1 | A wave is coming. How high? | start the wave and watch it cross the Pacific |
| 2 | How fast is a wave? | change the depth of the ocean |
| 3 | How does a computer store an ocean? | cut the way to Hawaii into pieces |
| 4 | Is the computer faster than the wave? | race 11 hours of ocean on your device |
| 5 | What ruins a forecast? | hurry, save memory, or trust the model too much |
| 6 | Where did it start? | find the earthquake from three buoys |
| 7 | Would you warn Hawaii? | decide before you know the answer |

After that the same method has to face the real tsunami of 11 March 2011.

## Does it work?

The rule for the check was fixed before the first fit. The method saw 90 minutes
of data from three buoys near Japan and predicted three others across the ocean:

| Buoy | Arrival | Highest wave |
|---|---|---|
| 51407, near Hawaii | 9 minutes too early | 20 % too low |
| 46404, off Oregon | 9 minutes too early | 4 % too high |
| 46411, off California | 8 minutes too early | 2 % too low |

Its 90 % range was too narrow, though: after the arrival it held the real curve
only 20 to 52 % of the time. The page says so, and why.

## How it works

**The wave.** Linear shallow water equations on the sphere, on real sea-floor
data. Such a long wave moves with the speed

$$c = \sqrt{g h}$$

where $h$ is the depth. Twice the depth does not mean twice the speed.

**The time step.** Too large a step and the errors feed each other:

$$\Delta t \le \frac{1}{\sqrt{g h \left(\frac{1}{\Delta x^2} + \frac{1}{\Delta y^2}\right)}}$$

**The earthquake.** 14 patches of sea floor, fitted to the buoys with Bayesian
least squares. The result is not one height but a range.

**The warning.** If a missed wave is ten times worse than a false alarm, a
warning pays off from a chance of $1/11$, about 9 %.

The page is plain HTML, CSS and JavaScript: no framework, no cookies, no
analytics, less than 1 MB.

## Start here

Needs [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run python scripts/build_site.py
python3 -m http.server -d site 8000      # http://localhost:8000
```

## Tests

The numerics exist twice, in Python (NumPy) as the reference and in JavaScript
for the page. The tests compare the two with each other, with an exact solution
and with the records of 2011.

```bash
uv run ruff check . && uv run ruff format --check .
uv run pytest -q
node --test "tests/js/*.test.js"
uv run playwright install --only-shell chromium && uv run pytest -q -m e2e
```

`ENJOYER_BROWSER=firefox` or `webkit` runs the browser tests in another browser.

| Folder | Content |
|---|---|
| `src/enjoyer/` | the tested numerics in Python |
| `web/` | the page |
| `data/` | sea floor, buoy records and stored runs |
| `scripts/` | downloads, long runs and the build |
| `tests/` | Python, JavaScript and browser tests |

## Author, data and licences

Made by [Luka Piljic](https://www.linkedin.com/in/luka-piljic/).

Sea floor: [ETOPO 2022](https://doi.org/10.25921/fd45-gt74). Buoy records:
[DART](https://doi.org/10.7289/V5F18WNS). Both come from the NOAA National
Centers for Environmental Information.

Code: MIT. Text and figures: CC BY 4.0. The outside data and copied files are
listed in [docs/COPIED.md](docs/COPIED.md).
