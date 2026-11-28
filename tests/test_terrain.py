"""Is the terrain in each SVG in the right place and unstretched?

The reference is built independently of the build pipeline: raw Copernicus tiles in
plain lat/lon, resampled onto a local metre grid (equirectangular with cos(lat), which is
accurate to well under 1% over a few km). For every hike we:
  * check the SVG's width/height in metres match its viewBox and the true ground distance,
  * check the highest peak in the reference lands on the SVG's top contour,
  * save test-screenshots/terrain-<slug>.png: reference hillshade with the SVG contours on top.
"""
import json
import math
import re

import numpy as np
import pytest
import rasterio
from PIL import Image, ImageDraw
from pyproj import Geod, Transformer
from scipy import ndimage

from conftest import REPO
from tools.topo import config, dem
from tools.topo.svg import read_meta

MANIFEST = json.loads((REPO / "topo" / "manifest.json").read_text(encoding="utf-8"))
GEOD = Geod(ellps="WGS84")


def parse_paths(svg_text):
    """[(elev, cls, [polyline arrays])] from our compact path format (M x y l dx dy ... [z])."""
    out = []
    for m in re.finditer(r'<path class="(\w+)" data-elev="([\d.-]+)"[^>]* d="([^"]+)"', svg_text):
        cls, elev, d = m.group(1), float(m.group(2)), m.group(3)
        parts = []
        for sub in re.findall(r"M[^M]+", d):
            closed = sub.endswith("z")
            head, _, rel = sub.rstrip("z").partition("l")
            nums = lambda s: [float(v) for v in re.findall(r"-?(?:\d+\.?\d*|\.\d+)", s)]
            start = np.array(nums(head[1:]))
            pts = [start]
            r = nums(rel)
            for i in range(0, len(r) - 1, 2):
                pts.append(pts[-1] + np.array(r[i:i + 2]))
            if closed:
                pts.append(start)
            parts.append(np.array(pts))
        out.append((elev, cls, parts))
    return out


def reference_grid(lat0, lon0, width_m, height_m, nx=800):
    """Raw Copernicus elevation on a local metre grid centred on (lat0, lon0), north up."""
    ny = round(nx * height_m / width_m)
    xs = (np.arange(nx) + 0.5) / nx * width_m - width_m / 2
    ys = height_m / 2 - (np.arange(ny) + 0.5) / ny * height_m
    X, Y = np.meshgrid(xs, ys)
    # metres -> degrees on the ellipsoid at lat0
    m_per_deg_lat = 111132.954 - 559.822 * math.cos(2 * math.radians(lat0))
    m_per_deg_lon = 111412.84 * math.cos(math.radians(lat0)) - 93.5 * math.cos(3 * math.radians(lat0))
    lat = lat0 + Y / m_per_deg_lat
    lon = lon0 + X / m_per_deg_lon
    bounds = (lon.min() - .01, lat.min() - .01, lon.max() + .01, lat.max() + .01)
    paths, _ = dem._cop_tiles(bounds, log=lambda *a: None)
    z = np.full(X.shape, np.nan)
    for p in paths:
        with rasterio.open(p) as src:
            a = src.read(1).astype(float)
            t = src.transform                                  # north-up tiles: no rotation terms
            col, row = (lon - t.c) / t.a, (lat - t.f) / t.e
            inside = (col >= 0) & (col < src.width) & (row >= 0) & (row < src.height)
            # pixel-is-area: sample at (row - .5, col - .5) for centre-based bilinear
            vals = ndimage.map_coordinates(a, [row[inside] - .5, col[inside] - .5], order=1, mode="nearest")
            z[inside] = vals
    return z


def hillshade(z, cell, az=315, alt=45):
    gy, gx = np.gradient(z, cell)
    slope = np.arctan(np.hypot(gx, gy))
    aspect = np.arctan2(-gx, gy)
    a, b = math.radians(az), math.radians(alt)
    hs = math.sin(b) * np.cos(slope) + math.cos(b) * np.sin(slope) * np.cos(a - aspect)
    return np.clip(hs, 0, 1)


@pytest.mark.parametrize("hike", MANIFEST, ids=lambda h: h["slug"])
def test_terrain_matches_reference(hike, shots):
    svg = (REPO / hike["svg"]).read_text(encoding="utf-8")
    meta = read_meta(svg)
    vb = [float(v) for v in re.search(r'viewBox="([^"]+)"', svg).group(1).split()]
    W, H = vb[2], vb[3]
    wm, hm = float(meta["width-m"]), float(meta["height-m"])
    lat0, lon0 = float(meta["lat"]), float(meta["lon"])

    # 1) same shape in metres as on screen: no stretch
    assert wm / hm == pytest.approx(W / H, rel=1e-3)

    # 2) the SVG's width is the true ground distance across the middle (UTM scale ≤ 0.04%)
    h = config.load(REPO / "hikes" / f"{hike['slug']}.yaml", read_photo_gps=False)
    from tools.topo import area as area_mod
    a = area_mod.resolve(h)
    to_ll = Transformer.from_crs(a.crs, 4326, always_xy=True)
    ymid = (a.ymin + a.ymax) / 2
    (lo1, la1), (lo2, la2) = to_ll.transform(a.xmin, ymid), to_ll.transform(a.xmax, ymid)
    _, _, ground = GEOD.inv(lo1, la1, lo2, la2)
    assert ground == pytest.approx(wm, rel=0.002), f"ground width {ground:.0f} m vs SVG {wm:.0f} m"

    # 3) the reference's highest point sits on the SVG's highest contours
    z = reference_grid(lat0, lon0, wm, hm)
    ny, nx = z.shape
    zi = np.where(np.isnan(z), -1e9, ndimage.gaussian_filter(np.nan_to_num(z), 2))
    margin = int(0.05 * nx)
    zi[:margin], zi[-margin:], zi[:, :margin], zi[:, -margin:] = -1e9, -1e9, -1e9, -1e9  # ignore edges
    r, c = np.unravel_index(np.argmax(zi), zi.shape)
    peak = np.array([(c + .5) / nx * W, (r + .5) / ny * H])
    zpeak = float(zi[r, c])
    paths = parse_paths(svg)
    # the contours just below the reference peak's own elevation must ring it (the map's
    # highest contours may belong to taller summits at the edge, which the reference skips)
    iv = float(meta["interval"])
    near = [p for e, _, ps in paths if zpeak - 3 * iv <= e <= zpeak for p in ps]
    assert near, f"no SVG contours within {3 * iv:g} m below the reference peak ({zpeak:.0f} m)"
    pts = np.vstack(near)
    miss_m = np.hypot(*(pts - peak).T).min() * wm / W
    assert miss_m < 250, f"reference peak is {miss_m:.0f} m from the SVG's top contours"

    # 4) picture for a human: reference hillshade with the SVG contours drawn on top
    hs = hillshade(np.nan_to_num(z, nan=np.nanmean(z)), wm / nx)
    img = Image.fromarray((60 + 170 * hs).astype(np.uint8)).convert("RGB")
    d = ImageDraw.Draw(img)
    s = nx / W
    for e, cls, ps in paths:
        for p in ps:
            d.line([tuple(q * s) for q in p], fill=(220, 40, 40) if cls == "index" else (255, 140, 60),
                   width=2 if cls == "index" else 1)
    d.ellipse([peak[0] * s - 6, peak[1] * s - 6, peak[0] * s + 6, peak[1] * s + 6], outline=(40, 120, 255), width=3)
    d.text((8, 8), f"{hike['name']}: Copernicus hillshade (independent) + SVG contours (red). "
                   f"Blue ring: reference peak, {miss_m:.0f} m from SVG contours at its elevation", fill=(0, 0, 0))
    img.save(shots / f"terrain-{hike['slug']}.png")
