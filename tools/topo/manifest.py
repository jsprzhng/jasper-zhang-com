"""Regenerate topo/manifest.json from every built hike with in_rotation: true."""
from __future__ import annotations

import json

from .build import OUT, URL_PREFIX, svg_path
from .config import Hike
from .svg import read_meta


def fmt_coords(lat: float, lon: float) -> str:
    return f"{abs(lat):.2f}°{'N' if lat >= 0 else 'S'} {abs(lon):.2f}°{'E' if lon >= 0 else 'W'}"


def fmt_elev(lo: float, hi: float) -> str:
    r = lambda v: int(round(v / 50.0) * 50)
    return f"{r(lo):,}–{r(hi):,} m"


def fmt_point_elev(v: float) -> str:
    return f"{int(round(v / 10.0) * 10):,} m"


def entry(hike: Hike) -> dict | None:
    p = svg_path(hike.slug)
    if not p.exists():
        return None
    m = read_meta(p.read_text(encoding="utf-8"))
    e = {
        "slug": hike.slug,
        "name": hike.name,
        "svg": f"{URL_PREFIX}{hike.slug}.svg",
        "coords": fmt_coords(float(m["lat"]), float(m["lon"])),
        # where the photo was taken if there is one, otherwise the map's range
        "elev": (fmt_point_elev(float(m["marker-elev"])) if "marker-elev" in m
                 else fmt_elev(float(m["elev-min"]), float(m["elev-max"]))),
        "interval_m": int(float(m["interval"])) if float(m["interval"]).is_integer() else float(m["interval"]),
    }
    if (OUT / f"{hike.slug}.webp").exists() and "marker-lat" in m:
        e["photo"] = f"{URL_PREFIX}{hike.slug}.webp"
    if hike.gallery:
        e["gallery"] = hike.gallery
    return e


def write(hikes: list[Hike]) -> tuple[list[dict], list[str]]:
    entries, skipped = [], []
    for h in hikes:
        if not h.in_rotation:
            continue
        e = entry(h)
        if e:
            entries.append(e)
        else:
            skipped.append(h.slug)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "manifest.json").write_text(json.dumps(entries, indent=2, ensure_ascii=False) + "\n",
                                       encoding="utf-8", newline="\n")
    return entries, skipped
