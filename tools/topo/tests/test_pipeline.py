"""Offline tests for the build pipeline (no downloads)."""
import re

import numpy as np
import pytest

from tools.topo import area as area_mod
from tools.topo import contours as ct
from tools.topo.config import Hike
from tools.topo.manifest import fmt_coords, fmt_elev, fmt_point_elev
from tools.topo.svg import path_d, read_meta, render


def hike(**kw):
    base = dict(slug="t", path=__import__("pathlib").Path("hikes/t.yaml"), name="T", location="center",
                center={"lat": 49.933, "lon": -123.03})
    return Hike(**(base | kw))


# ---------------------------------------------------------------- area

def test_center_area_is_in_metres_with_exact_aspect():
    a = area_mod.resolve(hike(span_km=8))
    assert a.crs.to_epsg() == 32610                    # UTM 10N for BC
    assert a.width == pytest.approx(8000) and a.height == pytest.approx(4500)
    assert a.lat == pytest.approx(49.933, abs=1e-6) and a.lon == pytest.approx(-123.03, abs=1e-6)


def test_bbox_area_grows_short_side_only():
    a = area_mod.resolve(hike(location="bbox", center=None,
                              bbox={"west": -123.10, "south": 49.88, "east": -122.96, "north": 49.98}))
    assert a.width / a.height == pytest.approx(16 / 9)
    # the bbox is ~10 km wide and ~11 km tall, so the height is kept and the width grows
    assert a.height == pytest.approx(11_120, rel=0.02)


def test_marker_containment():
    a = area_mod.resolve(hike(span_km=8))
    assert a.contains_lonlat(-123.0251, 49.9312)
    assert not a.contains_lonlat(-123.2, 49.933)


@pytest.mark.parametrize("lon, lat, epsg", [(-123, 49.9, 32610), (-80.5, 43.5, 32617), (151.2, -33.9, 32756)])
def test_utm_zone(lon, lat, epsg):
    assert area_mod.utm_crs(lon, lat).to_epsg() == epsg


# ---------------------------------------------------------------- interval

def test_auto_interval_targets_line_count():
    assert ct.auto_interval(1234, 2189, 40) == 25      # 38 levels, closest to 40
    assert ct.auto_interval(0, 400, 40) == 10
    assert ct.auto_interval(0, 3000, 40) == 100        # 31 levels beats 50 m (61)


def test_index_every_fifth():
    assert ct.is_index(2000, 25) and ct.is_index(1875, 25) and not ct.is_index(1900, 25)


# ---------------------------------------------------------------- contours on a synthetic hill

@pytest.fixture
def hill():
    w, h = 1600.0, 900.0
    xs, ys = np.linspace(0, w, 321), np.linspace(0, h, 181)
    X, Y = np.meshgrid(xs, ys)
    z = 1000 + 800 * np.exp(-(((X - 1000) / 350) ** 2 + ((Y - 450) / 250) ** 2))
    return z, xs, ys, w, h


def test_trace_simplify_sorted_and_tidy(hill):
    z, xs, ys, w, h = hill
    raw = ct.trace(z, xs, ys, 50)
    lines = ct.simplify(raw, 50, 0.6, w, h)
    elevs = [l.elev for l in lines]
    assert elevs == sorted(elevs)
    assert all(0 <= p[:, 0].min() and p[:, 0].max() <= w for l in lines for p in l.parts)
    assert any(l.index for l in lines) and any(not l.index for l in lines)


def test_labels_cut_the_line(hill):
    z, xs, ys, w, h = hill
    lines = ct.simplify(ct.trace(z, xs, ys, 50), 50, 0.6, w, h)
    labels = ct.place_labels(lines, w, h)
    assert 1 <= len(labels) <= 4
    for lb in labels:
        assert 0.1 * w < lb.x < 0.92 * w and -60 <= lb.angle <= 60
        # nothing from the labelled line passes right under the label
        ln = next(l for l in lines if l.elev == lb.elev and l.index)
        pts = np.vstack(ln.parts)
        assert np.hypot(pts[:, 0] - lb.x, pts[:, 1] - lb.y).min() > 5


# ---------------------------------------------------------------- svg

def test_path_d_rounding_does_not_drift():
    pts = np.array([[0.04, 0.04], [0.14, 0.14], [0.24, 0.24], [100.26, 50.26]])
    d = path_d([pts], closed=False)
    nums = [float(n) for n in re.findall(r"-?\d*\.?\d+", d)]
    end = np.cumsum(np.array(nums).reshape(-1, 2), axis=0)[-1]
    assert end == pytest.approx([100.3, 50.3], abs=1e-9)


def test_svg_structure_and_meta(hill):
    z, xs, ys, w, h = hill
    c = ct.Contours(50, 0.6, ct.simplify(ct.trace(z, xs, ys, 50), 50, 0.6, w, h))
    text = render(c, w, h, {"slug": "t", "name": "A & B"}, (800, 450), "topo/t.webp")
    assert 'preserveAspectRatio="xMidYMid slice"' in text and "width=" not in text.split(">")[0]
    assert 'stroke="currentColor"' in text and 'fill="none"' in text
    assert text.count('pathLength="1"') == len(c.lines)
    assert '<g class="photo-marker" data-photo="topo/t.webp"' in text
    assert read_meta(text)["name"] == "A & B"
    assert not re.search(r"\d\.\d\d", text.split("<path", 1)[1])   # 1 decimal place at most


# ---------------------------------------------------------------- manifest formatting

def test_formatting():
    assert fmt_coords(49.933, -123.03) == "49.93°N 123.03°W"
    assert fmt_coords(-33.9, 151.2) == "33.90°S 151.20°E"
    assert fmt_elev(1234, 2189) == "1,250–2,200 m"
    assert fmt_point_elev(1483.4) == "1,480 m" and fmt_point_elev(746) == "750 m"


def test_elevation_at_the_photo_is_interpolated_from_the_dem():
    from types import SimpleNamespace
    from tools.topo.build import _elev_at
    z = np.arange(36, dtype=float).reshape(6, 6) * 10          # +10 m per column, +60 m per row
    grid = SimpleNamespace(z=z, res=30.0, pad=1)
    area = SimpleNamespace(xmin=0.0, ymax=120.0)
    assert _elev_at(grid, area, 15, 105) == pytest.approx(70)     # centre of the first core pixel
    assert _elev_at(grid, area, 30, 105) == pytest.approx(75)     # halfway to the next column
    assert _elev_at(grid, area, 30, 90) == pytest.approx(105)     # and halfway down a row
    z[2, 2] = np.nan
    assert _elev_at(grid, area, 30, 90) is None                   # no data → no elevation
