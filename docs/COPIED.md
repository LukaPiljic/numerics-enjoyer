# Copied files and outside data

This repository needs no other one to build or run. The design is that of
numerics-explorer. Copy a newer version over the unchanged files to follow it;
what this page adds is in `web/page.css`.

| Here | From numerics-explorer | Changed |
|---|---|---|
| `web/style.css` | `web/style.css` | no |
| `web/motion.css` | `web/motion.css` | no |
| `web/favicon.svg` | `web/favicon.svg` | no |
| `web/fonts/*.woff2`, `web/licenses/OFL-*.txt` | `notebooks/part1/public/fonts/` | only the four `latin` files |
| `web/fonts.css` | `web/fonts.css` | only the four `latin` faces |
| `web/js/theme.js`, the inline script in `<head>` | `web/app.js`, `web/index.html` | rewritten as a module |

## The font of the formulas

`web/fonts/stix-two-math-subset.woff2` is STIX Two Math (SIL Open Font License
1.1, `web/licenses/OFL-STIXTwoMath.txt`), cut down to the signs the page uses.
A formula with a new sign needs a new cut from
https://github.com/google/fonts/tree/main/ofl/stixtwomath:

```bash
uvx --from 'fonttools[woff]' pyftsubset STIXTwoMath-Regular.ttf \
  --text='0123456789=≤≥<>≈+−()/√∑Δ𝑎𝑏𝑐𝑑𝑒𝑔ℎ𝑖𝑘𝑚𝑛𝑝𝑡𝑤𝑥𝑦𝐻𝑇abcdefghijklmnopqrstuvwxyzHT ' \
  --layout-features=ssty --flavor=woff2 --output-file=stix-two-math-subset.woff2
```

## Outside data

| File | Source | Terms |
|---|---|---|
| `data/seafloor.npz` | NOAA National Centers for Environmental Information, 2022: ETOPO 2022 15 Arc-Second Global Relief Model, https://doi.org/10.25921/fd45-gt74, accessed 27 December 2026. The 60 arc-second bedrock version, cut out and averaged to 0.125° by `scripts/fetch_data.py` | CC0 1.0, stated in NOAA's metadata record for the dataset. Its "otherRestrictions" entries are the liability notes, the citation and this dedication. Not to be used for navigation |
| `data/dart_2011.csv` | National Oceanic and Atmospheric Administration, 2005: Deep-Ocean Assessment and Reporting of Tsunamis (DART). NOAA National Centers for Environmental Information, https://doi.org/10.7289/V5F18WNS, accessed 27 December 2026. The records of six buoys in March 2011, tide removed, one value per minute by `scripts/fetch_data.py` | No licence is named on NOAA's page for these data; it asks for this citation |
