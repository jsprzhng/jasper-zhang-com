"""Write contour lines as a compact, CSS-stylable SVG."""
from __future__ import annotations

import re
from html import escape

import numpy as np

from .contours import FONT, Contours, Line


def _r(v: float) -> str:
    """1 decimal place, without '-0' or trailing '.0'."""
    s = f"{v:.1f}"
    if s.endswith(".0"):
        s = s[:-2]
    return "0" if s in ("-0", "") else s


def _c(v: float) -> str:
    """Path-data number: like _r, and also drop the leading zero ('0.6' -> '.6')."""
    s = _r(v)
    if s.startswith("0."):
        return s[1:]
    if s.startswith("-0."):
        return "-" + s[2:]
    return s


def _pair(dx: float, dy: float) -> str:
    a, b = _c(dx), _c(dy)
    return a + ("" if b.startswith("-") else " ") + b


def path_d(parts: list[np.ndarray], closed: bool) -> str:
    """Relative commands computed from *rounded* absolute points, so rounding never drifts."""
    out = []
    for part in parts:
        q = np.round(part, 1)
        if closed and len(q) > 2 and np.allclose(q[0], q[-1]):
            q = q[:-1]
        seg = [f"M{_pair(*q[0])}"]
        if len(q) > 1:
            deltas = np.round(np.diff(q, axis=0), 1)
            seg.append("l" + " ".join(_pair(*d) for d in deltas))
        if closed:
            seg.append("z")
        out.append("".join(seg))
    # tidy: "1 -2" -> "1-2" is already handled; collapse " -" -> "-"
    return re.sub(r" -", "-", "".join(out))


def render(c: Contours, w: float, h: float, meta: dict, marker: tuple[float, float] | None,
           photo_url: str | None) -> str:
    vb = f"0 0 {_r(w)} {_r(h)}"
    attrs = " ".join(f'data-{k}="{escape(str(v), quote=True)}"' for k, v in meta.items())
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" class="topo-svg" viewBox="{vb}" '
        f'preserveAspectRatio="xMidYMid slice" {attrs}>',
        # vector-effect isn't inherited, so set it once here instead of on every path
        "<style>.topo-svg path{vector-effect:non-scaling-stroke}</style>",
        '<g fill="none" stroke="currentColor" stroke-linejoin="round" stroke-linecap="round">',
    ]
    for ln in sorted(c.lines, key=lambda l: l.elev):
        cls = "index" if ln.index else "minor"
        out.append(f'<path class="{cls}" data-elev="{ln.elev:.0f}" pathLength="1" d="{path_d(ln.parts, ln.closed)}"/>')
    out.append("</g>")
    if c.labels:
        out.append(f'<g class="elev-labels" fill="currentColor" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" '
                   f'font-size="{_r(FONT)}" text-anchor="middle" dominant-baseline="central">')
        for lb in c.labels:
            out.append(f'<text x="{_r(lb.x)}" y="{_r(lb.y)}" transform="rotate({_r(lb.angle)} {_r(lb.x)} {_r(lb.y)})">{lb.elev:.0f}</text>')
        out.append("</g>")
    if marker and photo_url:
        mx, my = marker
        out.append(f'<g class="photo-marker" data-photo="{escape(photo_url, quote=True)}" '
                   f'transform="translate({_r(mx)} {_r(my)})"><circle r="6"/></g>')
    out.append("</svg>")
    return "\n".join(out) + "\n"


ROOT_RE = re.compile(r"<svg\b[^>]*>", re.S)
ATTR_RE = re.compile(r'data-([\w-]+)="([^"]*)"')


def read_meta(svg_text: str) -> dict:
    m = ROOT_RE.search(svg_text)
    if not m:
        return {}
    from html import unescape
    return {k: unescape(v) for k, v in ATTR_RE.findall(m.group(0))}
