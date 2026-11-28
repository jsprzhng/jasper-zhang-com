"""Turn an elevation grid into simplified contour lines in SVG coordinates."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
from contourpy import LineType, contour_generator
from scipy import ndimage
from shapely import LineString, MultiLineString, box

NICE = [10, 20, 25, 50, 100, 200]            # auto-interval candidates
ESCALATE = NICE + [250, 500, 1000]           # extra steps the budget loop may use
TOLERANCES = [0.6, 0.9, 1.3, 1.8, 2.5]       # simplify tolerance in SVG units (viewBox 1600 wide)
SVG_W = 1600.0
INDEX_EVERY = 5


@dataclass
class Line:
    elev: float
    index: bool
    parts: list[np.ndarray]      # one or more subpaths (several once a label cuts a gap)
    closed: bool = False


@dataclass
class Label:
    elev: float
    x: float
    y: float
    angle: float


@dataclass
class Contours:
    interval: float
    tolerance: float
    lines: list[Line]
    labels: list[Label] = field(default_factory=list)


# --------------------------------------------------------------------------- grid prep

def smooth(z: np.ndarray, sigma_px: float) -> np.ndarray:
    """Gaussian smoothing that ignores NaNs (normalised convolution)."""
    if sigma_px <= 0:
        return z.copy()
    nan = np.isnan(z)
    filled = np.where(nan, 0.0, z)
    num = ndimage.gaussian_filter(filled, sigma_px, mode="nearest")
    den = ndimage.gaussian_filter((~nan).astype(np.float32), sigma_px, mode="nearest")
    with np.errstate(invalid="ignore", divide="ignore"):
        out = num / den
    out[nan] = np.nan
    return out


def level_count(zmin: float, zmax: float, interval: float) -> int:
    return max(0, math.floor(zmax / interval) - math.ceil(zmin / interval) + 1)


def auto_interval(zmin: float, zmax: float, target: int) -> float:
    """The nice interval whose number of contour levels is closest to `target`."""
    return min(NICE, key=lambda i: (abs(level_count(zmin, zmax, i) - target), -i))


def levels(zmin: float, zmax: float, interval: float) -> list[float]:
    lo, hi = math.ceil(zmin / interval), math.floor(zmax / interval)
    return [k * interval for k in range(lo, hi + 1)]


def is_index(level: float, interval: float) -> bool:
    return round(level / interval) % INDEX_EVERY == 0


# --------------------------------------------------------------------------- tracing

def trace(z: np.ndarray, xs: np.ndarray, ys: np.ndarray, interval: float) -> dict[float, list[np.ndarray]]:
    """Raw (unsimplified) contour polylines for every level, keyed by elevation."""
    zmin, zmax = float(np.nanmin(z)), float(np.nanmax(z))
    gen = contour_generator(x=xs, y=ys, z=np.ma.masked_invalid(z), line_type=LineType.Separate)
    return {lv: [ln for ln in gen.lines(lv) if len(ln) >= 2] for lv in levels(zmin, zmax, interval)}


def _geoms(g):
    if g.is_empty:
        return []
    if isinstance(g, LineString):
        return [g]
    if isinstance(g, MultiLineString):
        return list(g.geoms)
    return [p for p in getattr(g, "geoms", []) if isinstance(p, LineString)]


def simplify(raw: dict[float, list[np.ndarray]], interval: float, tol: float, w: float, h: float) -> list[Line]:
    """Simplify, clip to the viewBox and drop tiny loops / slivers. Sorted lowest first."""
    frame = box(0, 0, w, h)
    min_loop = 0.015 * w          # closed loops smaller than this across are noise
    min_len = 0.012 * w           # open fragments shorter than this too
    out: list[Line] = []
    for lv in sorted(raw):
        idx = is_index(lv, interval)
        for pts in raw[lv]:
            closed = len(pts) > 3 and np.allclose(pts[0], pts[-1])
            ls = LineString(pts).simplify(tol, preserve_topology=False)
            inside = frame.contains(ls)
            for g in _geoms(ls if inside else ls.intersection(frame)):
                c = np.asarray(g.coords)
                if len(c) < 2:
                    continue
                if inside and closed:
                    span = max(np.ptp(c[:, 0]), np.ptp(c[:, 1]))
                    if span < min_loop or len(c) < 4:
                        continue
                elif g.length < min_len:
                    continue
                out.append(Line(lv, idx, [c], closed=inside and closed))
    return out


# --------------------------------------------------------------------------- labels

FONT = 13.0                       # label font size in SVG units
CHAR_W = 0.6 * FONT               # monospace advance


def _arc(c: np.ndarray) -> np.ndarray:
    return np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(c, axis=0).T))])


def _point_at(c, s, d):
    i = int(np.clip(np.searchsorted(s, d) - 1, 0, len(c) - 2))
    t = 0.0 if s[i + 1] == s[i] else (d - s[i]) / (s[i + 1] - s[i])
    return c[i] + t * (c[i + 1] - c[i])


def place_labels(lines: list[Line], w: float, h: float, want: int = 4) -> list[Label]:
    """Put 3-4 elevation labels on straight stretches of index contours, and cut the line behind them."""
    cands = []
    for li, ln in enumerate(lines):
        if not ln.index:
            continue
        c = ln.parts[0]
        s = _arc(c)
        L = len(f"{ln.elev:.0f}") * CHAR_W + 14          # label length + gap on both sides
        if s[-1] < 3 * L:
            continue
        for d in np.arange(L, s[-1] - L, L / 3):
            a, b = _point_at(c, s, d - L / 2), _point_at(c, s, d + L / 2)
            mid = _point_at(c, s, d)
            if not (0.1 * w < mid[0] < 0.92 * w and 0.12 * h < mid[1] < 0.88 * h):
                continue                                   # stay away from the edges
            inner = c[(s > d - L / 2) & (s < d + L / 2)]
            chord = b - a
            n = np.hypot(*chord)
            if n < 0.9 * L:
                continue
            rel = inner - a
            dev = (np.abs(chord[0] * rel[:, 1] - chord[1] * rel[:, 0]) / n) if len(inner) else np.array([0.0])
            if dev.max() > 2.0:
                continue                                   # not straight enough
            ang = math.degrees(math.atan2(chord[1], chord[0]))
            if ang > 90:
                ang -= 180
            elif ang <= -90:
                ang += 180
            if abs(ang) > 60:
                continue                                   # steep text reads badly
            # prefer the right-hand side (the hero text sits on the left), flat-ish, straight
            score = mid[0] / w - abs(ang) / 180 - dev.max() / 10
            cands.append((score, li, d, L, mid, ang))

    chosen, used_lines, used_elev = [], set(), set()
    for score, li, d, L, mid, ang in sorted(cands, key=lambda t: -t[0]):
        if li in used_lines or lines[li].elev in used_elev:
            continue
        if any(math.hypot(mid[0] - m[0], mid[1] - m[1]) < 0.2 * w for _, _, _, m, _ in chosen):
            continue
        chosen.append((li, d, L, mid, ang))
        used_lines.add(li)
        used_elev.add(lines[li].elev)
        if len(chosen) == want:
            break

    labels = []
    for li, d, L, mid, ang in chosen:
        ln = lines[li]
        c = ln.parts[0]
        s = _arc(c)
        a0, a1 = d - L / 2, d + L / 2
        before = np.vstack([c[s < a0], _point_at(c, s, a0)])
        after = np.vstack([_point_at(c, s, a1), c[s > a1]])
        if ln.closed:                                      # a cut loop becomes one open line
            ln.parts = [np.vstack([after, before[1:]])]
            ln.closed = False
        else:
            ln.parts = [p for p in (before, after) if len(p) >= 2]
        labels.append(Label(ln.elev, float(mid[0]), float(mid[1]), float(ang)))
    return labels
