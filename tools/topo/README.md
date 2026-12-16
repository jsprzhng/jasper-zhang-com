# Topo backgrounds

Turns hikes into contour-line SVGs for the home page hero. Output goes to `topo/` (served
by the site): `<slug>.svg`, `<slug>.webp` (photo) and `manifest.json`.

**One-time setup** (Windows, from the repo root):
```sh
py -3.12 -m venv .venv      # or: <path to python 3.12> -m venv .venv
.venv\Scripts\python -m pip install -r tools/topo/requirements-dev.txt
```

## Add a hike in 3 steps

1. `.venv\Scripts\python -m tools.topo new joffre-lakes` creates `hikes/joffre-lakes.yaml`.
2. Edit it: set `name` and **one** location (`center`, `gpx` or `bbox`). Optionally add a `photo`.
3. `.venv\Scripts\python -m tools.topo build`, then `... preview joffre-lakes` to check it. Commit
   `hikes/` and `topo/`.

Or, in Claude Code: `/add-hike Joffre Lakes, center 50.3400, -122.4800, photo hikes/photos/joffre.jpg`.

## Commands

| Command | Does |
| --- | --- |
| `new <slug>` | copy `hikes/_template.yaml` to `hikes/<slug>.yaml` |
| `build [<slug>] [--force]` | build hikes whose config, GPX, photo or tool code changed, then the manifest |
| `preview <slug> [--no-open]` | light + dark preview with the draw-in, in `.preview/<slug>.html` |
| `list` | interval, paths, size, rotation and status of every hike |

## Config options (`hikes/<slug>.yaml`)

| Key | Default | Meaning |
| --- | --- | --- |
| `name` | required | shown in the hero's coordinate tag |
| `center: {lat, lon}` | | map centre, **latitude first** |
| `span_km` | 8 | map width around `center` |
| `gpx` | | fit the map to a track, plus `padding_km` (default 1) |
| `bbox: {west, south, east, north}` | | exact area. Precedence: bbox > gpx > center |
| `photo` | | shown from the marker; position from its EXIF GPS |
| `marker: {lat, lon}` | | marker position; overrides the photo's EXIF |
| `gallery` | | a page (e.g. `gallery-joffre-lakes.html`) the photo card's caption links to |
| `interval_m` | auto | contour interval. Auto picks 10/20/25/50/100/200 m, closest to `target_lines` (40) levels |
| `smoothing` | 1.0 | Gaussian sigma in 30 m DEM pixels (0 = off) |
| `aspect` | "16:9" | map shape; the area grows (never shrinks) to fit it |
| `source` | copernicus | `copernicus` (global 30 m) or `nrcan` (Canada only, MRDEM-30) |
| `in_rotation` | true | `false` keeps the hike but leaves it out of the site |

Paths can be relative to `hikes/` (`photos/x.jpg`) or the repo root (`hikes/photos/x.jpg`).
Every 5th level is an index contour (thicker, some labelled). Budgets: ≤ 100 KB and ≤ 400 paths.
Over budget, the build raises the simplify tolerance, then the interval, and reports it.

## Fixing common problems

- **Too busy**: set a bigger `interval_m` (e.g. 50), lower `target_lines`, raise `smoothing`
  to 1.5–2, or make `span_km` smaller. "changed: interval raised…" in the output means the
  budget already did this for you.
- **Too empty / flat**: smaller `interval_m` (10 or 20), or a bigger `span_km` to take in more relief.
- **"latitude … outside ±90" or "swapping lat and lon would put it inside"**: you wrote
  longitude first. Western-hemisphere longitudes are negative (BC ≈ -123, Ontario ≈ -80).
- **"open ocean" / "centre looks like it's in the ocean"**: swapped coordinates or a missing minus sign.
- **"photo has no GPS data"**: your phone stripped it (common when photos are shared through
  messaging apps), so add `marker: { lat: ..., lon: ... }`. To get coordinates, right-click
  the spot in Google Maps and click the numbers to copy them.
- **"marker is outside the map area"**: fix the marker, or widen the map with `span_km` / `padding_km`.
- **Downloads**: tiles cache in `.cache/dem/` (delete it to re-download). Nothing needs an API key.

## Removing a hike

Set `in_rotation: false` in its `hikes/<slug>.yaml` to hide it but keep it, then run `build`.
To delete it for good, remove `hikes/<slug>.yaml`, its photo, `topo/<slug>.svg` and
`topo/<slug>.webp`, then run `build` to refresh the manifest. Keep at least two hikes in
rotation so the "↻ another hike" button shows.

## Tests

```powershell
# once: install the browsers into .cache/ms-playwright, where the tests look for them
# (without PLAYWRIGHT_BROWSERS_PATH, Playwright installs them in your user profile instead)
$env:PLAYWRIGHT_BROWSERS_PATH = "$PWD\.cache\ms-playwright"
.venv\Scripts\python -m playwright install chromium firefox
.venv\Scripts\python -m pytest                                 # everything (a few minutes)
.venv\Scripts\python -m pytest tools/topo/tests                # just the build tool (offline, fast)
```

The browser tests (`tests/`) run the home page in Chromium and Firefox, using two frozen
sample hikes in `tests/fixtures/topo/` so they don't depend on your real hikes. They check the draw-in,
the reload fade, reduced motion, the "another hike" button, the photo marker with mouse, keyboard
and touch, text contrast over the map, quiet failure, and 4× CPU throttling (Chromium only).
`tests/test_terrain.py` compares each SVG with an independent hillshade. Screenshots and timings
go to `test-screenshots/`, which is git-ignored.
