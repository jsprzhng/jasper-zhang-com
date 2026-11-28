# Build: topographic hero background system for my portfolio site

You are working in my personal engineering portfolio website repo. I want a reusable
system that turns real hikes I've done into contour-line SVGs, and a hero section that
shows a random one on each visit with a draw-in animation. The most important goal is
the **foundation**: adding a new hike later should take me about one minute, either by
dropping a small config file in a folder and running one command, or by running a
`/add-hike` slash command.

**Before writing any code:** inspect the repo (framework, build tool, where static assets
are served from, where the hero/home page lives), then give me a short plan: the file
layout, the packages you'll use, and anything you need me to decide. Wait for my OK.
Ask before installing anything system-wide. Commit to git at each milestone below, with
clear messages, so I can roll back.

---

## Part 1: Hike config files (the foundation)

Each hike is one file: `hikes/<slug>.yaml`. I write these by hand, so keep them short,
with sensible defaults for everything except the name and the location.

```yaml
name: Garibaldi Lake
# Location: give ONE of these three. Precedence if several are given: bbox > gpx > center.
center: { lat: 49.9330, lon: -123.0300 }   # decimal degrees, latitude first
span_km: 8                                  # width of the map around the center (default 8)
# gpx: hikes/gpx/garibaldi.gpx              # alternative: fit the map to my track (+ padding)
# bbox: { west: -123.10, south: 49.88, east: -122.96, north: 49.98 }

# Photo marker (optional). Give a photo with GPS data in its EXIF, or exact coordinates.
photo: photos/garibaldi.jpg                 # shown when the marker is hovered, tapped or focused
# marker: { lat: 49.9312, lon: -123.0251 }  # overrides the photo's EXIF location

# Optional overrides (defaults are computed automatically)
# interval_m: 40          # contour interval; default = auto (see Part 2)
# target_lines: 40        # how many contour lines the auto interval aims for
# smoothing: 1.0          # Gaussian sigma in DEM pixels before contouring
# aspect: "16:9"
# padding_km: 1.0         # extra margin around a GPX track
# source: copernicus      # copernicus (default) | nrcan
# in_rotation: true       # false = keep the file but don't show it on the site
```

Also create:
- `hikes/_template.yaml`: a commented copy of the above for me to duplicate.
- `hikes/gpx/` and wherever source photos should live (put them under `hikes/` unless
  the repo has a better convention, and explain your choice).

**Validate every config and fail with a clear message** on any of these:
- None of center/gpx/bbox is given.
- Latitude and longitude look swapped (lat outside ±90, or a point that lands in the
  ocean or far outside the expected region). Warn, don't silently fix.
- The photo has no GPS data and no `marker` is given. Warn and skip the marker.
- The marker falls outside the map area.

---

## Part 2: The build tool

Make it a Python package at `tools/topo/` with a CLI. Use pure-pip packages where
possible (`rasterio`, `numpy`, `scipy`, `matplotlib` or `scikit-image` for contouring,
`shapely`, `pyproj`, `gpxpy`, `pyyaml`, `Pillow`/`exifread`). Avoid requiring a system
GDAL install; if `rasterio` wheels work on my machine, that's enough. Put the
dependencies in `tools/topo/requirements.txt` and use a virtual environment.

Commands:
- `python -m tools.topo new <slug>`: copy the template to `hikes/<slug>.yaml`.
- `python -m tools.topo build`: build every hike whose config or tool code changed since
  the last build (hash-based cache), then regenerate the manifest. `--force` rebuilds all.
- `python -m tools.topo build <slug>`: build one hike.
- `python -m tools.topo preview <slug>`: write and open a standalone HTML preview of that
  hike's SVG, in light and dark mode side by side, with the draw-in animation, so I can
  judge density without running the whole site.
- `python -m tools.topo list`: table of hikes, interval, path count, SVG size, in rotation.

The pipeline for each hike:
1. **Resolve the area** from bbox / GPX (+ padding) / center + span. Expand it to the
   configured aspect ratio, measured in metres, not degrees.
2. **Get elevation data.**
   - Default: Copernicus GLO-30 (30 m, global), from the public AWS Open Data bucket,
     no API key needed. Download only the 1°×1° tiles the area needs.
   - `source: nrcan`: NRCan elevation data (e.g. MRDEM/HRDEM) for Canadian locations.
     If it isn't practical to implement cleanly, tell me and leave it as a stub.
   - Cache downloads in `.cache/dem/` and add `.cache/` to `.gitignore`.
3. **Reproject to the correct UTM zone** before doing anything else, so the terrain isn't
   stretched. Crop to the area.
4. **Smooth lightly** (Gaussian, `smoothing` sigma) so the lines aren't jagged.
5. **Choose the interval.** If `interval_m` isn't set, pick the "nice" value
   (10, 20, 25, 50, 100, 200 m) that gives the closest to `target_lines` distinct
   contour levels across the elevation range. Every 5th level is an **index contour**.
6. **Generate the contours**, then simplify them (shapely, with a tolerance tuned to the
   output size) and drop tiny closed loops that would just be visual noise.
7. **Write the SVG** to the site's static assets folder, e.g. `<static>/topo/<slug>.svg`:
   - `viewBox` only, no fixed width/height; `preserveAspectRatio="xMidYMid slice"`.
   - No fills; `stroke="currentColor"`; `vector-effect="non-scaling-stroke"`.
   - Each contour is a `<path>` with `class="index"` or `class="minor"`,
     `data-elev="1850"` and `pathLength="1"` (needed for the draw-in animation).
   - Paths are sorted by elevation, lowest first.
   - Elevation labels (monospace, e.g. `1850`) on 3–4 index contours, placed on
     reasonably straight stretches away from the map edges, with the line cut behind
     each label so the text stays legible.
   - The photo marker, if any: `<g class="photo-marker" data-photo="...">` at the
     reprojected position.
   - Coordinates rounded to 1 decimal place.
8. **Process the photo** (if any) into a web-sized WebP/AVIF next to the SVG, with EXIF
   data stripped (keep only what's needed for the marker position, which goes in the
   manifest).
9. **Enforce budgets.** Target SVG ≤ 100 KB and ≤ 400 paths. If a hike exceeds them, try
   a larger simplify tolerance and then a larger interval automatically. Report what you
   changed. Fail with a clear message if it still doesn't fit.

**Manifest:** regenerate `<static>/topo/manifest.json` from every hike with
`in_rotation: true`:
```json
{ "slug": "garibaldi", "name": "Garibaldi Lake", "svg": "/topo/garibaldi.svg",
  "coords": "49.93°N 123.03°W", "elev": "1,400–2,100 m", "interval_m": 40,
  "photo": "/topo/garibaldi.webp" }
```
`coords` is the map centre, formatted with N/S/E/W. `elev` is the min–max elevation of
the cropped area, rounded to the nearest 50 m.

**Docs:** write `tools/topo/README.md` that explains, in under a page, how to add a new
hike in 3 steps, every config option, and how to fix common problems (map too busy or too
empty, swapped coordinates, photo with no GPS data).

---

## Part 3: The hero section

Add the background to the hero section (the top section of the home page with my name
and tagline). Fit the repo's existing structure and styling; don't restructure the page.

**Layout and readability**
- The topo layer is absolutely positioned behind the hero content, with `aria-hidden="true"`
  and `pointer-events: none` (except on the photo marker).
- My name, tagline and buttons render immediately and are never animated or delayed.
- Fade the contours out behind the text block with a CSS `mask-image` gradient so the
  text never sits on dense lines.
- Line colour comes from CSS: about 8% opacity for minor lines in light mode and about
  12% in dark mode; index lines about 1.5× that opacity and slightly thicker. Put these
  values in CSS custom properties at the top of the stylesheet so I can tune them.
- A coordinate tag in a bottom corner, monospace and small:
  `Garibaldi Lake · 49.93°N 123.03°W · elev. 1,400–2,100 m`, with an
  "↻ another hike" button next to it.

**Choosing the map**
- On load, fetch the manifest and pick a random hike, never the same as the last one
  shown (store the last slug in `localStorage`; wrap every storage access in try/catch,
  because storage can be unavailable).
- Only the chosen SVG is downloaded. Inline it into the DOM so CSS can style the paths.
- If the manifest or SVG fails to load, the hero just shows without a background. No
  errors visible to the visitor.
- The "↻ another hike" button swaps to a different hike without reloading the page and
  always plays the draw-in.

**Draw-in animation**
- The first load of a browser session draws the contours in. Later loads in the same
  session (track it with `sessionStorage`) just fade in over about 300 ms.
- Draw by elevation, lowest first, so the terrain seems to rise: each path's
  `animation-delay` = `normalizedElevation × 0.6s`, plus `0.25s` for minor lines, so
  index lines lead. Each path draws over about 0.9 s using `stroke-dasharray: 1` /
  `stroke-dashoffset: 1 → 0` (this relies on `pathLength="1"`). Total about 1.8 s at most.
- The coordinate tag fades in after the drawing finishes.
- `prefers-reduced-motion: reduce`: no draw, no fade. The map is simply there.

**Photo marker**
- A small circle with a subtle pulse ring (no pulse with reduced motion).
- It must work with hover, tap and keyboard: make it a real `<button>` with an
  `aria-label` like "Photo taken at Garibaldi Lake". Show the photo in a small card
  near the marker. Dismiss on Escape, on tapping outside, or on moving the mouse away.
  The card must stay on screen at every viewport size.

---

## Part 4: The `/add-hike` slash command

Create a Claude Code project command at `.claude/commands/add-hike.md` so that in future
sessions I can type something like:

`/add-hike Joffre Lakes, center 50.3400, -122.4800, photo hikes/photos/joffre.jpg`

or give a GPX file instead of coordinates. The command should:
1. Work out the slug and write `hikes/<slug>.yaml` (asking me only if something
   essential is missing or ambiguous, like which way round the coordinates are).
2. Run the build for that hike and then the manifest.
3. Open the preview and report the interval chosen, the path count, the SVG size and
   any warnings.
4. Suggest one adjustment if the map looks too busy or too empty, but don't apply it
   without asking.
5. Not commit. I'll review and commit myself.

---

## Part 5: Test before you finish

1. Build one sample hike from the config example above (Garibaldi Lake, BC) to prove
   the pipeline works end to end. Then tell me how to replace it with my own hikes.
2. Check the SVG is within budget and that the terrain isn't stretched (compare its
   shape against a real map of the area).
3. Run the site locally and check: draw-in on first load, fade on reload, reduced motion,
   dark mode, the "another hike" button, the marker with mouse, keyboard and a narrow
   mobile viewport, and that the text is readable over every part of the background.
4. Test the animation with Chrome DevTools CPU throttling (4×). If it stutters, lower the
   path budget and tell me.
5. Finish with a short summary: files created, commands to remember, and anything you
   couldn't do or stubbed out.
