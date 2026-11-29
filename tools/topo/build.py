"""Build one hike: config → area → DEM → contours → SVG (+ photo), within budget."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from . import area as area_mod
from . import contours as ct
from . import dem
from .config import REPO, ConfigError, Hike
from .photo import make_web_copy
from .svg import read_meta, render

OUT = REPO / "topo"                    # served by the site at /topo/
URL_PREFIX = "topo/"                   # relative, so the site also works below the domain root
MAX_BYTES = 100 * 1024
MAX_PATHS = 400
TOOL_DIR = Path(__file__).resolve().parent
NATIVE_RES = 30.0                      # metres; `smoothing` is a sigma in these pixels


@dataclass
class Result:
    slug: str
    built: bool
    interval: float = 0
    paths: int = 0
    size: int = 0
    tolerance: float = 0
    labels: int = 0
    marker: bool = False
    warnings: list[str] = field(default_factory=list)
    changes: list[str] = field(default_factory=list)


def tool_hash() -> str:
    h = hashlib.sha256()
    for p in sorted(TOOL_DIR.glob("*.py")):
        if p.name in ("cli.py", "__main__.py", "preview.py"):   # don't affect the output
            continue
        h.update(p.name.encode())
        h.update(p.read_bytes())
    return h.hexdigest()


def input_hash(hike: Hike) -> str:
    h = hashlib.sha256(tool_hash().encode())
    for p in (hike.path, hike.gpx, hike.photo):
        if p:
            h.update(p.read_bytes())
    return h.hexdigest()[:16]


def svg_path(slug: str) -> Path:
    return OUT / f"{slug}.svg"


def is_current(hike: Hike) -> bool:
    p = svg_path(hike.slug)
    return p.exists() and read_meta(p.read_text(encoding="utf-8")).get("hash") == input_hash(hike)


def _to_svg(area, x, y, w, h):
    return ((x - area.xmin) / area.width * w, (area.ymax - y) / area.height * h)


def build(hike: Hike, force: bool = False, log=print) -> Result:
    res = Result(hike.slug, built=False, warnings=list(hike.warnings))
    if not force and is_current(hike):
        meta = read_meta(svg_path(hike.slug).read_text(encoding="utf-8"))
        res.interval, res.paths = float(meta.get("interval", 0)), int(meta.get("paths", 0))
        res.size = svg_path(hike.slug).stat().st_size
        return res

    area = area_mod.resolve(hike)

    # ---- marker must be on the map (checked before any download)
    marker_svg = None
    w, h = ct.SVG_W, round(ct.SVG_W / hike.aspect, 1)
    if hike.marker:
        if not area.contains_lonlat(hike.marker["lon"], hike.marker["lat"]):
            src = "photo's EXIF" if hike.marker_from == "exif" else "`marker`"
            raise ConfigError(f"hikes/{hike.path.name}: the photo marker ({hike.marker['lat']}, "
                              f"{hike.marker['lon']}, from the {src}) is outside the map area. "
                              "Fix the marker, or widen the map (span_km / padding_km).")
        mx, my = area.to_utm(hike.marker["lon"], hike.marker["lat"])
        marker_svg = _to_svg(area, mx, my, w, h)

    grid = dem.grid_for(area, hike.source, log=log)
    p = grid.pad
    core = grid.z[p:-p, p:-p]
    if np.isnan(core).mean() > 0.2:
        res.warnings.append(f"{np.isnan(core).mean():.0%} of the map has no elevation data "
                            "(outside the source's coverage?)")
    zmin, zmax = float(np.nanmin(core)), float(np.nanmax(core))
    marker_elev = _elev_at(grid, area, mx, my) if marker_svg else None
    cy, cx = core.shape[0] // 2, core.shape[1] // 2
    centre = core[cy - 1:cy + 2, cx - 1:cx + 2]
    if grid.missing_tiles or (np.nanmax(centre) <= 0.5):
        res.warnings.append("the map centre looks like it's in the ocean (elevation ≈ 0). "
                            "Check the coordinates aren't swapped or missing a minus sign.")
    if zmax - zmin < 20:
        res.warnings.append(f"the area is almost flat ({zmin:.0f}–{zmax:.0f} m), so there will be very few lines")

    # ---- grid → SVG coordinates (pixel centres), smoothing in native DEM pixels
    rows, cols = grid.z.shape
    xs = (np.arange(cols) - p + 0.5) * grid.res / area.width * w
    ys = (np.arange(rows) - p + 0.5) * grid.res / area.height * h
    z = ct.smooth(grid.z, hike.smoothing * NATIVE_RES / grid.res)

    # ---- interval + budget loop
    interval = hike.interval_m or ct.auto_interval(zmin, zmax, hike.target_lines)
    first_interval = interval
    steps = [i for i in ct.ESCALATE if i > interval]
    result = None
    for iv in [interval] + steps:
        raw = ct.trace(z, xs, ys, iv)
        for tol in ct.TOLERANCES:
            lines = ct.simplify(raw, iv, tol, w, h)
            if len(lines) > MAX_PATHS:
                continue
            c = ct.Contours(iv, tol, lines)
            c.labels = ct.place_labels(c.lines, w, h)
            text = _render(hike, area, c, w, h, zmin, zmax, marker_svg, marker_elev)
            if len(text.encode()) <= MAX_BYTES:
                result = (c, text)
                break
        if result:
            break
    if not result:
        raise ConfigError(f"hikes/{hike.path.name}: can't fit the SVG in {MAX_BYTES // 1024} KB / "
                          f"{MAX_PATHS} paths even at a {ct.ESCALATE[-1]} m interval. "
                          "Make the map smaller (span_km) or raise `smoothing`.")
    c, text = result
    if c.tolerance != ct.TOLERANCES[0]:
        res.changes.append(f"simplify tolerance raised {ct.TOLERANCES[0]} → {c.tolerance} to fit the budget")
    if c.interval != first_interval:
        res.changes.append(f"interval raised {first_interval:g} → {c.interval:g} m to fit the budget")

    # ---- write outputs
    OUT.mkdir(parents=True, exist_ok=True)
    svg_path(hike.slug).write_text(text, encoding="utf-8", newline="\n")
    webp = OUT / f"{hike.slug}.webp"
    if hike.photo and marker_svg:
        make_web_copy(hike.photo, webp)
    elif webp.exists():
        webp.unlink()

    res.built = True
    res.interval, res.tolerance = c.interval, c.tolerance
    res.paths, res.labels = len(c.lines), len(c.labels)
    res.size = len(text.encode())
    res.marker = bool(marker_svg)
    if len(c.labels) < 3:
        res.warnings.append(f"only {len(c.labels)} elevation label(s) fit on straight index-contour stretches")
    return res


def _elev_at(grid, area, x, y) -> float | None:
    """Elevation at a UTM point, interpolated between the 4 nearest DEM pixel centres."""
    fj = (x - area.xmin) / grid.res + grid.pad - 0.5
    fi = (area.ymax - y) / grid.res + grid.pad - 0.5
    i0, j0 = int(np.floor(fi)), int(np.floor(fj))
    di, dj = fi - i0, fj - j0
    q = grid.z[i0:i0 + 2, j0:j0 + 2]
    if q.shape != (2, 2) or np.isnan(q).any():
        return None
    return float(q[0, 0] * (1 - di) * (1 - dj) + q[0, 1] * (1 - di) * dj
                 + q[1, 0] * di * (1 - dj) + q[1, 1] * di * dj)


def _render(hike, area, c, w, h, zmin, zmax, marker_svg, marker_elev=None) -> str:
    meta = {
        "hash": input_hash(hike), "slug": hike.slug, "name": hike.name,
        "lat": f"{area.lat:.5f}", "lon": f"{area.lon:.5f}",
        "elev-min": f"{zmin:.0f}", "elev-max": f"{zmax:.0f}",
        "interval": f"{c.interval:g}", "paths": len(c.lines),
        "width-m": f"{area.width:.0f}", "height-m": f"{area.height:.0f}", "crs": area.crs.to_string(),
    }
    photo_url = f"{URL_PREFIX}{hike.slug}.webp" if (hike.photo and marker_svg) else None
    if photo_url:
        meta["marker-lat"], meta["marker-lon"] = f"{hike.marker['lat']:.5f}", f"{hike.marker['lon']:.5f}"
        if marker_elev is not None:
            meta["marker-elev"] = f"{marker_elev:.0f}"
    return render(c, w, h, meta, marker_svg, photo_url)
