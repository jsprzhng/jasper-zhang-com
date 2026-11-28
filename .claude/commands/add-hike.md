---
description: Add a hike to the hero's topo background rotation (writes hikes/<slug>.yaml, builds, previews)
argument-hint: <name>, center <lat>, <lon> | gpx <file> | bbox <w,s,e,n> [, photo <file>] [, span <km>] [, interval <m>] [, source nrcan]
allowed-tools: Read, Write, Edit, Glob, Bash(.venv/Scripts/python.exe -m tools.topo:*), Bash(.venv\\Scripts\\python.exe -m tools.topo:*), Bash(cp:*), Bash(ls:*)
---

Add a hike to the topographic hero background. Request: **$ARGUMENTS**

The tool is documented in `tools/topo/README.md`, and every config option is in
`hikes/_template.yaml`. Run it with `.venv/Scripts/python.exe -m tools.topo …` from the repo root.

## 1. Write `hikes/<slug>.yaml`

- **Name and slug**: the name is as given ("Joffre Lakes"). The slug is lowercase with
  hyphens (`joffre-lakes`). If `hikes/<slug>.yaml` already exists, stop and ask whether to
  overwrite it or use another slug.
- **Location**: exactly ONE of the following.
  - `center: { lat: …, lon: … }`: latitude comes first. Decide the order like this:
    - If one value is outside ±90, it must be the longitude, so the order is unambiguous.
      Use it and mention that you read it that way.
    - If both are within ±90 and the point "lat, lon as written" falls in North America
      (lat 24–84, lon −170 to −50), use it as written.
    - Otherwise (for example `-78.4, 45.6`), **ask me** which way round it is. Don't guess.
    - A Google Maps link like `…/@50.34,-122.48,15z` gives lat, lon in that order.
    - `span <km>` becomes `span_km`. Leave it out (default 8 km) unless given.
  - `gpx`: if the file isn't already in `hikes/gpx/`, copy it there and reference
    it as `gpx/<file>`.
  - `bbox`: as `{ west, south, east, north }`.
  - If no location is given at all, **ask me**. This is the one essential field.
- **Photo** (optional): if it isn't already in `hikes/photos/`, copy it there and reference
  it as `photos/<file>`. If I give a marker position, add `marker: { lat, lon }`.
- Only add other options (`interval_m`, `smoothing`, `source: nrcan`, …) if I asked for them.
  Keep the file short: a name, one location, the photo and marker, and only the options
  that were asked for.

Don't ask about anything else. Use the defaults.

## 2. Build it and the manifest

```
.venv/Scripts/python.exe -m tools.topo build <slug>
```

This builds that hike and regenerates `topo/manifest.json`. If it fails, show me the error
line and the likely fix from the README's "Fixing common problems". Don't loop on
retries with guessed changes.

## 3. Preview and report

```
.venv/Scripts/python.exe -m tools.topo preview <slug>
```

This opens a light/dark preview in the browser. Then report in a few lines:
- the interval chosen, the path count, the SVG size, and how many labels fit
- whether the photo marker was placed, and whether it came from the EXIF or from `marker`
- every `warning:` and `changed:` line from the build, quoted

## 4. Suggest at most one adjustment (don't apply it)

Judge from the build numbers:
- **Too busy**: more than ~250 paths, or the budget had to raise the interval/tolerance.
  Suggest a bigger `interval_m`, a smaller `span_km`, or `smoothing: 1.5`.
- **Too empty**: fewer than ~40 paths, or the elevation range is under ~15 intervals.
  Suggest a smaller `interval_m` or a bigger `span_km`.

Name the one change and the exact line to add, then ask if I want it. If the map looks fine,
say so and suggest nothing.

## 5. Don't commit

Leave the new and changed files (`hikes/…`, `topo/…`) uncommitted. I'll review and commit
them myself. End by listing the files that changed.
