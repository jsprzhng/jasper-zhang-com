"""Photo helpers: read the GPS position from EXIF, and make a web-sized copy."""
from __future__ import annotations

from pathlib import Path

from PIL import ExifTags, Image, ImageOps

GPS_IFD = ExifTags.IFD.GPSInfo


def _deg(dms, ref) -> float:
    d, m, s = (float(x) for x in dms)
    v = d + m / 60 + s / 3600
    return -v if str(ref).upper() in ("S", "W") else v


def read_gps(path: Path) -> dict | None:
    """Return {lat, lon} from the photo's EXIF, or None if it has no usable GPS data."""
    try:
        with Image.open(path) as im:
            gps = im.getexif().get_ifd(GPS_IFD)
    except (OSError, ValueError):
        return None
    try:
        lat = _deg(gps[2], gps.get(1, "N"))   # GPSLatitude, GPSLatitudeRef
        lon = _deg(gps[4], gps.get(3, "E"))   # GPSLongitude, GPSLongitudeRef
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        return None
    if lat == 0 and lon == 0:                 # some cameras write 0,0 when there's no fix
        return None
    return {"lat": round(lat, 6), "lon": round(lon, 6)}


def make_web_copy(src: Path, dest: Path, max_px: int = 960, quality: int = 80) -> tuple[int, int]:
    """Write a resized WebP with no metadata at all (EXIF, GPS, XMP and ICC are dropped)."""
    with Image.open(src) as im:
        im = ImageOps.exif_transpose(im)      # bake in the camera rotation before dropping EXIF
        im = im.convert("RGB")
        im.thumbnail((max_px, max_px), Image.LANCZOS)
        dest.parent.mkdir(parents=True, exist_ok=True)
        im.save(dest, "WEBP", quality=quality, method=6)   # no exif= / icc_profile= → stripped
        return im.size
