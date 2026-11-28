"""Standalone HTML preview of one hike's SVG: light and dark side by side, with the draw-in."""
from __future__ import annotations

import webbrowser
from html import escape

from .build import svg_path
from .config import REPO
from .svg import read_meta

PREVIEW_DIR = REPO / ".preview"

PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Preview · {name}</title>
<style>
  body {{ margin: 0; font: 14px/1.5 system-ui, sans-serif; background: #888; }}
  header {{ padding: 10px 16px; background: #222; color: #eee; display: flex; gap: 16px; align-items: center; flex-wrap: wrap; }}
  header code {{ color: #9fd; }}
  button {{ font: inherit; padding: 4px 12px; cursor: pointer; }}
  .panes {{ display: grid; grid-template-columns: 1fr 1fr; gap: 2px; }}
  @media (max-width: 900px) {{ .panes {{ grid-template-columns: 1fr; }} }}
  .pane {{ position: relative; aspect-ratio: 16 / 10; overflow: hidden; }}
  .pane .tag {{ position: absolute; left: 10px; top: 8px; font: 12px ui-monospace, monospace; opacity: .7; }}
  .pane svg {{ position: absolute; inset: 0; width: 100%; height: 100%; }}
  /* Same values as the site's custom properties in styles.css */
  .light {{ background: #fafaf9; color: #1c1917; --minor: .08; --index: .12; }}
  .dark  {{ background: #1b3a28; color: #f3efe2; --minor: .12; --index: .18; }}
  .topo-svg path.minor {{ stroke-opacity: var(--minor); stroke-width: 1; }}
  .topo-svg path.index {{ stroke-opacity: var(--index); stroke-width: 1.5; }}
  .topo-svg .elev-labels {{ fill-opacity: calc(var(--index) * 1.6); }}
  .topo-svg .photo-marker circle {{ fill: currentColor; fill-opacity: .7; }}
  .draw .topo-svg path {{
    stroke-dasharray: 1; stroke-dashoffset: 1;
    animation: draw .9s cubic-bezier(.3,.6,.3,1) forwards; animation-delay: var(--d, 0s);
  }}
  .draw .topo-svg .elev-labels {{ opacity: 0; animation: fade .4s ease 1.5s forwards; }}
  @keyframes draw {{ to {{ stroke-dashoffset: 0; }} }}
  @keyframes fade {{ to {{ opacity: 1; }} }}
</style></head>
<body>
<header>
  <strong>{name}</strong>
  <span>interval <code>{interval} m</code></span>
  <span>paths <code>{paths}</code></span>
  <span>size <code>{size_kb} KB</code></span>
  <span>elev <code>{elev}</code></span>
  <span>area <code>{area}</code></span>
  <button id="replay" type="button">Replay draw-in</button>
</header>
<div class="panes draw" id="panes">
  <div class="pane light"><span class="tag">light</span>{svg}</div>
  <div class="pane dark"><span class="tag">dark</span>{svg}</div>
</div>
<script>
  // Same delay formula as the site: normalised elevation × 0.6 s, +0.25 s for minor lines.
  function delays() {{
    document.querySelectorAll('.topo-svg').forEach(function (svg) {{
      var ps = svg.querySelectorAll('path[data-elev]'), lo = Infinity, hi = -Infinity;
      ps.forEach(function (p) {{ var e = +p.dataset.elev; lo = Math.min(lo, e); hi = Math.max(hi, e); }});
      ps.forEach(function (p) {{
        var n = hi > lo ? (p.dataset.elev - lo) / (hi - lo) : 0;
        p.style.setProperty('--d', (n * 0.6 + (p.classList.contains('minor') ? 0.25 : 0)).toFixed(3) + 's');
      }});
    }});
  }}
  delays();
  document.getElementById('replay').onclick = function () {{
    var el = document.getElementById('panes');
    el.classList.remove('draw'); void el.offsetWidth; el.classList.add('draw');
  }};
</script>
</body></html>
"""


def write(slug: str, open_browser: bool = True):
    p = svg_path(slug)
    if not p.exists():
        raise FileNotFoundError(f"topo/{slug}.svg doesn't exist yet. Run: python -m tools.topo build {slug}")
    svg = p.read_text(encoding="utf-8")
    m = read_meta(svg)
    from .manifest import fmt_elev
    html = PAGE.format(
        name=escape(m.get("name", slug)), interval=m.get("interval", "?"), paths=m.get("paths", "?"),
        size_kb=f"{p.stat().st_size / 1024:.1f}", elev=fmt_elev(float(m["elev-min"]), float(m["elev-max"])),
        area=f"{float(m['width-m']) / 1000:.1f} × {float(m['height-m']) / 1000:.1f} km", svg=svg)
    PREVIEW_DIR.mkdir(exist_ok=True)
    out = PREVIEW_DIR / f"{slug}.html"
    out.write_text(html, encoding="utf-8")
    if open_browser:
        webbrowser.open(out.as_uri())
    return out
