"""Load, default and validate hike configs (hikes/<slug>.yaml).

Errors stop the build for that hike. Warnings are printed but the build goes on.
Checks that need the resolved map area or elevation data (marker outside the
map, centre in the ocean) run later in the build, in build.py.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[2]
HIKES_DIR = REPO / "hikes"

# Where hikes are expected to be. A point outside this box gets a "check your
# coordinates" warning (not an error). Roughly Canada + the contiguous US + Alaska.
EXPECTED_REGION = {"west": -170.0, "south": 24.0, "east": -50.0, "north": 84.0}

DEFAULTS = {
    "span_km": 8.0,
    "interval_m": None,       # None = auto
    "target_lines": 40,
    "smoothing": 1.0,
    "aspect": "16:9",
    "padding_km": 1.0,
    "source": "copernicus",
    "in_rotation": True,
}
KNOWN_KEYS = {"name", "center", "gpx", "bbox", "photo", "marker", "gallery", *DEFAULTS}
SOURCES = {"copernicus", "nrcan"}
SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


class ConfigError(Exception):
    """A config problem that must be fixed before the hike can be built."""


@dataclass
class Hike:
    slug: str
    path: Path
    name: str
    location: str                     # "bbox" | "gpx" | "center" (the one actually used)
    center: dict | None = None
    gpx: Path | None = None
    bbox: dict | None = None
    photo: Path | None = None
    marker: dict | None = None        # from config, or filled from photo EXIF
    marker_from: str | None = None    # "config" | "exif"
    gallery: str | None = None        # site page the hero card's caption links to
    span_km: float = 8.0
    interval_m: float | None = None
    target_lines: int = 40
    smoothing: float = 1.0
    aspect: float = 16 / 9
    aspect_text: str = "16:9"
    padding_km: float = 1.0
    source: str = "copernicus"
    in_rotation: bool = True
    warnings: list[str] = field(default_factory=list)


# --------------------------------------------------------------------------- helpers

def resolve_path(value: str, what: str) -> Path:
    """Accept paths relative to hikes/ or to the repo root."""
    p = Path(value)
    candidates = [p] if p.is_absolute() else [HIKES_DIR / p, REPO / p]
    for c in candidates:
        if c.is_file():
            return c.resolve()
    tried = ", ".join(str(c.relative_to(REPO)) if c.is_relative_to(REPO) else str(c) for c in candidates)
    raise ConfigError(f"{what} file not found: '{value}' (looked for {tried})")


def _point(raw, key: str) -> dict:
    if not isinstance(raw, dict) or "lat" not in raw or "lon" not in raw:
        raise ConfigError(f"`{key}` must look like {{ lat: 49.93, lon: -123.03 }}")
    try:
        lat, lon = float(raw["lat"]), float(raw["lon"])
    except (TypeError, ValueError):
        raise ConfigError(f"`{key}` lat/lon must be numbers, got {raw!r}") from None
    if not -90 <= lat <= 90:
        hint = " It looks like lat and lon are swapped." if -90 <= lon <= 90 else ""
        raise ConfigError(f"`{key}` latitude {lat} is outside ±90.{hint}")
    if not -180 <= lon <= 180:
        raise ConfigError(f"`{key}` longitude {lon} is outside ±180.")
    return {"lat": lat, "lon": lon}


def in_region(lat: float, lon: float, r: dict = EXPECTED_REGION) -> bool:
    return r["south"] <= lat <= r["north"] and r["west"] <= lon <= r["east"]


def region_warning(lat: float, lon: float, key: str) -> str | None:
    """Warn (never fix) when a point is outside the expected region."""
    if in_region(lat, lon):
        return None
    if -90 <= lon <= 90 and in_region(lon, lat):
        return (f"`{key}` ({lat}, {lon}) is outside the expected region, but swapping lat and lon "
                f"would put it inside. Did you write lon first? Latitude comes first. Not changed.")
    return (f"`{key}` ({lat}, {lon}) is far outside the expected region "
            f"(see EXPECTED_REGION in tools/topo/config.py). Double-check the coordinates.")


def _positive(raw: dict, key: str, cast=float):
    v = raw[key]
    try:
        v = cast(v)
    except (TypeError, ValueError):
        raise ConfigError(f"`{key}` must be a number, got {v!r}") from None
    if v <= 0:
        raise ConfigError(f"`{key}` must be greater than 0, got {v}")
    return v


def parse_aspect(text) -> float:
    m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*[:/x]\s*(\d+(?:\.\d+)?)\s*", str(text))
    if not m or float(m[2]) == 0 or float(m[1]) == 0:
        raise ConfigError(f'`aspect` must look like "16:9", got {text!r}')
    return float(m[1]) / float(m[2])


# --------------------------------------------------------------------------- loading

def load(path: Path | str, read_photo_gps: bool = True) -> Hike:
    path = Path(path)
    slug = path.stem
    where = f"hikes/{path.name}"
    try:
        return _load(path, slug, read_photo_gps)
    except ConfigError as e:
        raise ConfigError(f"{where}: {e}") from None


def _load(path: Path, slug: str, read_photo_gps: bool) -> Hike:
    if not SLUG_RE.match(slug):
        raise ConfigError(f"file name '{slug}' should be a slug like 'joffre-lakes' "
                          "(lowercase letters, digits and hyphens)")
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as e:
        raise ConfigError(f"not valid YAML: {e}") from None
    if not isinstance(raw, dict):
        raise ConfigError("expected key: value pairs at the top level")

    warnings: list[str] = []
    unknown = sorted(set(raw) - KNOWN_KEYS)
    if unknown:
        warnings.append(f"unknown key(s) ignored: {', '.join(unknown)} (typo?)")

    name = raw.get("name")
    if not name or not str(name).strip():
        raise ConfigError("`name` is required")

    # ---- location: bbox > gpx > center
    given = [k for k in ("bbox", "gpx", "center") if raw.get(k) is not None]
    if not given:
        raise ConfigError("no location given. Add ONE of `center: { lat, lon }`, "
                          "`gpx: gpx/track.gpx` or `bbox: { west, south, east, north }`.")
    location = given[0]
    if len(given) > 1:
        warnings.append(f"several locations given ({', '.join(given)}); using `{location}` "
                        "(precedence bbox > gpx > center)")

    hike = Hike(slug=slug, path=path, name=str(name).strip(), location=location, warnings=warnings)

    if location == "bbox":
        b = raw["bbox"]
        if not isinstance(b, dict) or not {"west", "south", "east", "north"} <= set(b):
            raise ConfigError("`bbox` must have west, south, east and north")
        try:
            b = {k: float(b[k]) for k in ("west", "south", "east", "north")}
        except (TypeError, ValueError):
            raise ConfigError("`bbox` values must be numbers") from None
        for k in ("south", "north"):
            if not -90 <= b[k] <= 90:
                raise ConfigError(f"`bbox.{k}` {b[k]} is outside ±90. Are latitude and longitude swapped?")
        for k in ("west", "east"):
            if not -180 <= b[k] <= 180:
                raise ConfigError(f"`bbox.{k}` {b[k]} is outside ±180.")
        if b["south"] >= b["north"]:
            raise ConfigError(f"`bbox` south ({b['south']}) must be less than north ({b['north']})")
        if b["west"] >= b["east"]:
            raise ConfigError(f"`bbox` west ({b['west']}) must be less than east ({b['east']}) "
                              "(maps across the 180° meridian aren't supported)")
        hike.bbox = b
        w = region_warning((b["south"] + b["north"]) / 2, (b["west"] + b["east"]) / 2, "bbox")
        if w:
            warnings.append(w)
    elif location == "gpx":
        hike.gpx = resolve_path(str(raw["gpx"]), "GPX")
    else:
        hike.center = _point(raw["center"], "center")
        w = region_warning(hike.center["lat"], hike.center["lon"], "center")
        if w:
            warnings.append(w)

    # ---- options
    opts = {**DEFAULTS, **{k: v for k, v in raw.items() if k in DEFAULTS and v is not None}}
    hike.span_km = _positive(opts, "span_km")
    try:
        hike.padding_km = float(opts["padding_km"])
        hike.smoothing = float(opts["smoothing"])
    except (TypeError, ValueError):
        raise ConfigError("`padding_km` and `smoothing` must be numbers") from None
    if hike.padding_km < 0:
        raise ConfigError("`padding_km` can't be negative")
    if hike.smoothing < 0:
        raise ConfigError("`smoothing` can't be negative (0 turns it off)")
    hike.target_lines = _positive(opts, "target_lines", int)
    hike.interval_m = _positive(opts, "interval_m") if opts["interval_m"] is not None else None
    hike.aspect_text = str(opts["aspect"])
    hike.aspect = parse_aspect(opts["aspect"])
    hike.source = str(opts["source"]).lower()
    if hike.source not in SOURCES:
        raise ConfigError(f"`source` must be one of {', '.join(sorted(SOURCES))}, got {opts['source']!r}")
    if not isinstance(opts["in_rotation"], bool):
        raise ConfigError("`in_rotation` must be true or false")
    hike.in_rotation = opts["in_rotation"]

    # ---- photo + marker
    if raw.get("photo"):
        hike.photo = resolve_path(str(raw["photo"]), "Photo")
    if raw.get("marker") is not None:
        hike.marker = _point(raw["marker"], "marker")
        hike.marker_from = "config"
        if not hike.photo:
            warnings.append("`marker` given without a `photo`; the marker has nothing to show, so it is skipped")
            hike.marker, hike.marker_from = None, None
    elif hike.photo and read_photo_gps:
        from .photo import read_gps  # Pillow import only when needed
        gps = read_gps(hike.photo)
        if gps is None:
            warnings.append(f"photo '{hike.photo.name}' has no GPS data in its EXIF and no `marker` is "
                            "given, so the marker is skipped. Add `marker: {{ lat: ..., lon: ... }}` to place it.")
        else:
            hike.marker, hike.marker_from = gps, "exif"
    if hike.marker:
        w = region_warning(hike.marker["lat"], hike.marker["lon"], "marker")
        if w:
            warnings.append(w)

    # ---- gallery page linked from the photo card's caption (a page at the site root)
    if raw.get("gallery"):
        g = str(raw["gallery"]).strip().lstrip("/")
        if not (REPO / g).is_file():
            warnings.append(f"`gallery` page '{g}' doesn't exist, so the photo card won't link to it")
        else:
            hike.gallery = g

    return hike


def all_configs() -> list[Path]:
    """Every hikes/*.yaml except files starting with '_' (like _template.yaml)."""
    return sorted(p for p in HIKES_DIR.glob("*.yaml") if not p.name.startswith("_"))
