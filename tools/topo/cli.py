"""python -m tools.topo {new,build,preview,list}"""
from __future__ import annotations

import argparse
import re
import sys

from . import config
from .config import ConfigError, HIKES_DIR


def _say(msg=""):
    print(msg, flush=True)


def _load_all(strict: bool = True):
    hikes, errors = [], []
    for p in config.all_configs():
        try:
            hikes.append(config.load(p))
        except ConfigError as e:
            errors.append(str(e))
    return hikes, errors


def cmd_new(args) -> int:
    slug = args.slug.strip().lower()
    if not config.SLUG_RE.match(slug):
        _say(f"error: '{args.slug}' isn't a valid slug. Use lowercase letters, digits and hyphens, e.g. joffre-lakes")
        return 2
    dest = HIKES_DIR / f"{slug}.yaml"
    if dest.exists():
        _say(f"error: hikes/{slug}.yaml already exists")
        return 1
    text = (HIKES_DIR / "_template.yaml").read_text(encoding="utf-8")
    title = " ".join(w.capitalize() for w in slug.split("-"))
    text = re.sub(r"^name: .*$", f"name: {title}", text, count=1, flags=re.M)
    text = re.sub(r"^# Copy this file.*\n", "", text, count=1, flags=re.M)
    dest.write_text(text, encoding="utf-8", newline="\n")
    _say(f"created hikes/{slug}.yaml. Set the name and location, then run: python -m tools.topo build {slug}")
    return 0


def cmd_build(args) -> int:
    from . import build as b, manifest

    if args.slug:
        p = HIKES_DIR / f"{args.slug}.yaml"
        if not p.exists():
            _say(f"error: hikes/{args.slug}.yaml not found (run: python -m tools.topo new {args.slug})")
            return 1
        targets = [p]
    else:
        targets = config.all_configs()

    failed = 0
    for p in targets:
        try:
            hike = config.load(p)
            r = b.build(hike, force=args.force, log=_say)
        except ConfigError as e:
            failed += 1
            msg = str(e)
            _say(f"✗ {msg if msg.startswith('hikes/') else f'{p.stem}: {msg}'}")
            continue
        if r.built:
            _say(f"✓ {r.slug}: interval {r.interval:g} m · {r.paths} paths · {r.size / 1024:.1f} KB · "
                 f"{r.labels} labels · marker {'yes' if r.marker else 'no'}")
        else:
            _say(f"· {r.slug}: up to date ({r.paths} paths, {r.size / 1024:.1f} KB)")
        for c in r.changes:
            _say(f"    changed: {c}")
        for w in r.warnings:
            _say(f"    warning: {w}")

    hikes, errors = _load_all()
    entries, skipped = manifest.write(hikes)
    _say(f"manifest: {len(entries)} hike(s) in rotation → topo/manifest.json")
    if skipped:
        _say(f"    not built yet, left out: {', '.join(skipped)}")
    return 1 if failed else 0


def cmd_preview(args) -> int:
    from . import preview
    try:
        out = preview.write(args.slug, open_browser=not args.no_open)
    except FileNotFoundError as e:
        _say(f"error: {e}")
        return 1
    _say(f"preview: {out}")
    return 0


def cmd_list(args) -> int:
    from .build import is_current, svg_path
    from .svg import read_meta

    rows = [("slug", "name", "interval", "paths", "size", "rotation", "status")]
    for p in config.all_configs():
        try:
            h = config.load(p, read_photo_gps=False)
        except ConfigError as e:
            rows.append((p.stem, "-", "-", "-", "-", "-", "config error"))
            continue
        s = svg_path(h.slug)
        if s.exists():
            m = read_meta(s.read_text(encoding="utf-8"))
            status = "built" if is_current(h) else "stale"
            rows.append((h.slug, h.name, f"{m.get('interval')} m", m.get("paths", "?"),
                         f"{s.stat().st_size / 1024:.1f} KB", "yes" if h.in_rotation else "no", status))
        else:
            rows.append((h.slug, h.name, "-", "-", "-", "yes" if h.in_rotation else "no", "not built"))
    widths = [max(len(str(r[i])) for r in rows) for i in range(len(rows[0]))]
    for i, r in enumerate(rows):
        _say("  ".join(str(v).ljust(widths[j]) for j, v in enumerate(r)).rstrip())
        if i == 0:
            _say("  ".join("-" * w for w in widths))
    return 0


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")       # ✓, °, – on Windows consoles
    ap = argparse.ArgumentParser(prog="python -m tools.topo", description="Topographic hero backgrounds from hike configs.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("new", help="copy the template to hikes/<slug>.yaml")
    s.add_argument("slug")
    s.set_defaults(fn=cmd_new)
    s = sub.add_parser("build", help="build changed hikes (or one), then the manifest")
    s.add_argument("slug", nargs="?")
    s.add_argument("--force", action="store_true", help="rebuild even if nothing changed")
    s.set_defaults(fn=cmd_build)
    s = sub.add_parser("preview", help="open a light/dark preview of one hike")
    s.add_argument("slug")
    s.add_argument("--no-open", action="store_true", help="write the HTML but don't open a browser")
    s.set_defaults(fn=cmd_preview)
    s = sub.add_parser("list", help="table of hikes")
    s.set_defaults(fn=cmd_list)
    args = ap.parse_args(argv)
    return args.fn(args)
