"""Work out the map rectangle (in UTM metres) for a hike."""
from __future__ import annotations

from dataclasses import dataclass

import gpxpy
import numpy as np
from pyproj import CRS, Transformer

from .config import ConfigError, Hike


@dataclass
class Area:
    crs: CRS                  # UTM zone of the map centre
    xmin: float
    ymin: float
    xmax: float
    ymax: float
    lat: float                # map centre
    lon: float

    @property
    def width(self) -> float:
        return self.xmax - self.xmin

    @property
    def height(self) -> float:
        return self.ymax - self.ymin

    def to_utm(self, lon, lat):
        return Transformer.from_crs(4326, self.crs, always_xy=True).transform(lon, lat)

    def contains_lonlat(self, lon: float, lat: float) -> bool:
        x, y = self.to_utm(lon, lat)
        return self.xmin <= x <= self.xmax and self.ymin <= y <= self.ymax

    def lonlat_bounds(self, margin_deg: float = 0.005) -> tuple[float, float, float, float]:
        """(west, south, east, north) covering the whole UTM rectangle."""
        t = np.linspace(0, 1, 25)
        xs = np.concatenate([self.xmin + t * self.width, np.full_like(t, self.xmax),
                             self.xmax - t * self.width, np.full_like(t, self.xmin)])
        ys = np.concatenate([np.full_like(t, self.ymin), self.ymin + t * self.height,
                             np.full_like(t, self.ymax), self.ymax - t * self.height])
        lon, lat = Transformer.from_crs(self.crs, 4326, always_xy=True).transform(xs, ys)
        return (min(lon) - margin_deg, min(lat) - margin_deg, max(lon) + margin_deg, max(lat) + margin_deg)


def utm_crs(lon: float, lat: float) -> CRS:
    zone = int((lon + 180) // 6) % 60 + 1
    return CRS.from_epsg((32600 if lat >= 0 else 32700) + zone)


def _fit_aspect(cx, cy, w, h, aspect):
    """Grow the short side so width / height == aspect (never shrink)."""
    if w / h < aspect:
        w = h * aspect
    else:
        h = w / aspect
    return cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2


def _gpx_points(hike: Hike) -> tuple[np.ndarray, np.ndarray]:
    try:
        g = gpxpy.parse(hike.gpx.read_text(encoding="utf-8"))
    except Exception as e:  # gpxpy raises several exception types
        raise ConfigError(f"hikes/{hike.path.name}: can't read GPX '{hike.gpx.name}': {e}") from None
    pts = [(p.longitude, p.latitude) for t in g.tracks for s in t.segments for p in s.points]
    pts += [(p.longitude, p.latitude) for r in g.routes for p in r.points]
    pts += [(p.longitude, p.latitude) for p in g.waypoints]
    if len(pts) < 2:
        raise ConfigError(f"hikes/{hike.path.name}: GPX '{hike.gpx.name}' has fewer than 2 points")
    a = np.array(pts)
    return a[:, 0], a[:, 1]


def resolve(hike: Hike) -> Area:
    if hike.location == "center":
        lat, lon = hike.center["lat"], hike.center["lon"]
        crs = utm_crs(lon, lat)
        cx, cy = Transformer.from_crs(4326, crs, always_xy=True).transform(lon, lat)
        w = hike.span_km * 1000
        box = _fit_aspect(cx, cy, w, w / hike.aspect, hike.aspect)
    else:
        if hike.location == "bbox":
            b = hike.bbox
            t = np.linspace(0, 1, 25)
            lons = np.concatenate([b["west"] + t * (b["east"] - b["west"]), np.full_like(t, b["east"]),
                                   b["east"] - t * (b["east"] - b["west"]), np.full_like(t, b["west"])])
            lats = np.concatenate([np.full_like(t, b["south"]), b["south"] + t * (b["north"] - b["south"]),
                                   np.full_like(t, b["north"]), b["north"] - t * (b["north"] - b["south"])])
            pad = 0.0
        else:
            lons, lats = _gpx_points(hike)
            pad = hike.padding_km * 1000
        lon0 = (lons.min() + lons.max()) / 2
        lat0 = (lats.min() + lats.max()) / 2
        crs = utm_crs(lon0, lat0)
        xs, ys = Transformer.from_crs(4326, crs, always_xy=True).transform(lons, lats)
        w = xs.max() - xs.min() + 2 * pad
        h = ys.max() - ys.min() + 2 * pad
        w, h = max(w, 500.0), max(h, 500.0)       # a GPX of a short walk still gets a sensible map
        box = _fit_aspect((xs.min() + xs.max()) / 2, (ys.min() + ys.max()) / 2, w, h, hike.aspect)

    xmin, ymin, xmax, ymax = box
    lon, lat = Transformer.from_crs(crs, 4326, always_xy=True).transform((xmin + xmax) / 2, (ymin + ymax) / 2)
    if (xmax - xmin) > 200_000:
        raise ConfigError(f"hikes/{hike.path.name}: map is {(xmax - xmin) / 1000:.0f} km wide; "
                          "keep it under 200 km (check span_km / bbox / GPX)")
    return Area(crs, xmin, ymin, xmax, ymax, float(lat), float(lon))
