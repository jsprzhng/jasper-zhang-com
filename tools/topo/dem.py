"""Fetch elevation data and resample it onto the hike's UTM grid.

copernicus: Copernicus GLO-30 (global, 30 m) from the public AWS Open Data bucket.
            Only the 1°×1° tiles the map needs are downloaded, then cached in .cache/dem/.
nrcan:      NRCan MRDEM-30 (Canada, 30 m). It's one huge cloud-optimised GeoTIFF, so only
            the window around the map is read over HTTP; that window is cached too.
"""
from __future__ import annotations

import hashlib
import math
import shutil
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.merge import merge
from rasterio.transform import from_origin
from rasterio.warp import reproject, transform_bounds
from rasterio.windows import from_bounds

from .area import Area
from .config import REPO, ConfigError

CACHE = REPO / ".cache" / "dem"
COP_URL = "https://copernicus-dem-30m.s3.amazonaws.com/{n}/{n}.tif"
NRCAN_URL = "https://canelevation-dem.s3.ca-central-1.amazonaws.com/mrdem-30/mrdem-30-dtm.tif"
NODATA = -32767.0
UA = {"User-Agent": "topo-build/1.0"}


@dataclass
class Grid:
    z: np.ndarray        # elevation (m), row 0 = north; NaN where there's no data
    res: float           # metres per pixel
    pad: int             # extra pixels around the map on every side
    missing_tiles: int   # Copernicus tiles that don't exist (open ocean)


# --------------------------------------------------------------------------- copernicus

def cop_tile_name(lat: int, lon: int) -> str:
    ns = f"N{lat:02d}" if lat >= 0 else f"S{-lat:02d}"
    ew = f"E{lon:03d}" if lon >= 0 else f"W{-lon:03d}"
    return f"Copernicus_DSM_COG_10_{ns}_00_{ew}_00_DEM"


def _download(url: str, dest: Path) -> bool:
    """Download to dest. Returns False if the server says the file doesn't exist."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(dest.suffix + ".part")
    req = urllib.request.Request(url, headers=UA)
    try:
        with urllib.request.urlopen(req, timeout=60) as r, open(part, "wb") as f:
            total = int(r.headers.get("Content-Length") or 0)
            done = 0
            while chunk := r.read(1 << 20):
                f.write(chunk)
                done += len(chunk)
                if total and sys.stderr.isatty():
                    print(f"\r    {dest.name}: {done * 100 // total}%", end="", file=sys.stderr)
        if total and sys.stderr.isatty():
            print(file=sys.stderr)
    except urllib.error.HTTPError as e:
        part.unlink(missing_ok=True)
        if e.code in (403, 404):        # the bucket answers 403/404 for tiles that don't exist
            return False
        raise ConfigError(f"download failed ({e.code}) for {url}") from None
    except (urllib.error.URLError, TimeoutError) as e:
        part.unlink(missing_ok=True)
        raise ConfigError(f"download failed for {url}: {e}. Are you online?") from None
    shutil.move(part, dest)
    return True


def _cop_tiles(bounds, log) -> tuple[list[Path], int]:
    w, s, e, n = bounds
    paths, missing = [], 0
    for lat in range(math.floor(s), math.floor(n) + 1):
        for lon in range(math.floor(w), math.floor(e) + 1):
            name = cop_tile_name(lat, lon)
            p = CACHE / "copernicus" / f"{name}.tif"
            absent = p.with_suffix(".absent")
            if p.exists():
                paths.append(p)
            elif absent.exists():
                missing += 1
            else:
                log(f"  downloading Copernicus tile {name} (~30 MB, cached afterwards)")
                if _download(COP_URL.format(n=name), p):
                    paths.append(p)
                else:
                    absent.parent.mkdir(parents=True, exist_ok=True)
                    absent.touch()
                    missing += 1
    return paths, missing


# --------------------------------------------------------------------------- nrcan

def _nrcan_window(bounds, log) -> Path:
    """Read just the map's window from MRDEM-30 and cache it as a small GeoTIFF."""
    key = hashlib.sha1(repr(tuple(round(b, 4) for b in bounds)).encode()).hexdigest()[:16]
    p = CACHE / "nrcan" / f"mrdem30_{key}.tif"
    if p.exists():
        return p
    log("  reading NRCan MRDEM-30 window over HTTP")
    p.parent.mkdir(parents=True, exist_ok=True)
    try:
        with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_USERAGENT=UA["User-Agent"]):
            with rasterio.open("/vsicurl/" + NRCAN_URL) as src:
                l, b, r, t = transform_bounds("EPSG:4326", src.crs, *bounds, densify_pts=21)
                win = from_bounds(l, b, r, t, src.transform).round_offsets().round_lengths()
                data = src.read(1, window=win, boundless=True, fill_value=src.nodata)
                prof = src.profile | {"driver": "GTiff", "height": data.shape[0], "width": data.shape[1],
                                      "transform": src.window_transform(win), "compress": "deflate",
                                      "tiled": False, "blockxsize": None, "blockysize": None}
    except rasterio.errors.RasterioIOError as e:
        raise ConfigError(f"couldn't read NRCan MRDEM: {e}. Are you online?") from None
    if np.all(data == prof["nodata"]):
        raise ConfigError("NRCan MRDEM has no data here. It only covers Canada; "
                          "use `source: copernicus` (or check the coordinates).")
    with rasterio.open(p, "w", **prof) as dst:
        dst.write(data, 1)
    return p


# --------------------------------------------------------------------------- grid

def grid_for(area: Area, source: str, log=print, target_px: int = 640, pad: int = 3) -> Grid:
    """Elevation on a UTM grid covering the area (+ pad pixels), about target_px wide."""
    res = min(max(area.width / target_px, 10.0), 90.0)
    cols = math.ceil(area.width / res) + 2 * pad
    rows = math.ceil(area.height / res) + 2 * pad
    dst_transform = from_origin(area.xmin - pad * res, area.ymax + pad * res, res, res)
    dst = np.full((rows, cols), np.nan, np.float32)
    bounds = area.lonlat_bounds()

    missing = 0
    if source == "nrcan":
        srcs = [_nrcan_window(bounds, log)]
    else:
        srcs, missing = _cop_tiles(bounds, log)
        if not srcs:
            raise ConfigError("no Copernicus elevation tiles exist for this area, so it's open ocean. "
                              "Check the coordinates (are lat and lon swapped, or is a sign missing?).")

    datasets = [rasterio.open(p) for p in srcs]
    try:
        nodata = datasets[0].nodata if datasets[0].nodata is not None else NODATA
        mosaic, m_transform = merge(datasets, bounds=None if source == "nrcan" else bounds,
                                    nodata=nodata)
        src_crs = datasets[0].crs
    finally:
        for d in datasets:
            d.close()
    src = mosaic[0].astype(np.float32)
    src[src == nodata] = np.nan
    if source == "copernicus" and missing:
        src = np.nan_to_num(src, nan=0.0)          # missing Copernicus tiles are sea

    reproject(source=src, destination=dst, src_transform=m_transform, src_crs=src_crs,
              src_nodata=np.nan, dst_transform=dst_transform, dst_crs=area.crs,
              dst_nodata=np.nan, resampling=Resampling.bilinear)
    if np.isnan(dst).all():
        raise ConfigError("no elevation data for this area (check the coordinates)")
    return Grid(dst, res, pad, missing)
