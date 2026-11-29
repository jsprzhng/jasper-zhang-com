"""End-to-end checks of the hero contour background in Chromium and Firefox."""
import io
import json

import numpy as np
import pytest
from PIL import Image

from conftest import REPO

# The tests run against two frozen hikes in tests/fixtures/topo/ (served in place of the site's
# topo/ folder), so they don't change when real hikes are added to or removed from the rotation.
FIXTURES = REPO / "tests" / "fixtures" / "topo"
MANIFEST = json.loads((FIXTURES / "manifest.json").read_text(encoding="utf-8"))
_TYPES = {".json": "application/json", ".svg": "image/svg+xml", ".webp": "image/webp"}


def _serve_fixture(route):
    name = route.request.url.split("?")[0].rsplit("/", 1)[-1]
    f = FIXTURES / name
    if f.is_file():
        route.fulfill(status=200, content_type=_TYPES.get(f.suffix, "application/octet-stream"), body=f.read_bytes())
    else:
        route.fulfill(status=404, body="not found")


def pin_manifest(ctx):
    ctx.route("**/topo/*", _serve_fixture)


SLUGS = [h["slug"] for h in MANIFEST]
WITH_PHOTO = next(h["slug"] for h in MANIFEST if h.get("photo"))
DESKTOP = {"width": 1440, "height": 860}
MOBILE = {"width": 375, "height": 740}


_open_contexts = []


@pytest.fixture(autouse=True)
def _close_contexts():
    """Close every browser context a test opened, so idle pages (with their pulse
    animations) don't keep running in the background and skew later timings."""
    yield
    while _open_contexts:
        try:
            _open_contexts.pop().close()
        except Exception:
            pass


def other(slug):
    return next(s for s in SLUGS if s != slug)


def new_page(browser, *, show=WITH_PHOTO, errors=None, **ctx_kw):
    """A fresh browser session whose first map will be `show` (the script never repeats
    the last-shown hike, so we mark the other one as last, once per session)."""
    ctx = browser.new_context(**({"viewport": DESKTOP} | ctx_kw))
    _open_contexts.append(ctx)
    pin_manifest(ctx)
    ctx.add_init_script(f"""try {{
        if (!sessionStorage.getItem('test:init')) {{
            localStorage.setItem('topo:last', {json.dumps(other(show))});
            sessionStorage.setItem('test:init', '1');
        }} }} catch (e) {{}}""")
    page = ctx.new_page()
    if errors is not None:
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(str(e)))
    return page


def state(page):
    return page.evaluate("""() => ({
        slug: localStorage.getItem('topo:last'),
        cls: document.querySelector('.topo').className,
        paths: document.querySelectorAll('.topo svg path').length,
        tag: document.querySelector('.topo-tag').hidden ? null : document.querySelector('.topo-tag-text').textContent,
        marker: !document.querySelector('.topo-marker').hidden,
        card: !document.querySelector('.topo-card').hidden,
        expanded: document.querySelector('.topo-marker').getAttribute('aria-expanded'),
    })""")


def drawn_fraction(page):
    """Average stroke-dashoffset progress of all paths: 0 = nothing drawn, 1 = fully drawn."""
    return page.evaluate("""() => {
        const ps = [...document.querySelectorAll('.topo svg path')];
        if (!ps.length) return 0;
        return ps.reduce((a, p) => a + (1 - parseFloat(getComputedStyle(p).strokeDashoffset || 0)), 0) / ps.length;
    }""")


def card_on_screen(page, vp):
    r = page.evaluate("(() => { const r = document.querySelector('.topo-card').getBoundingClientRect();"
                      " return [r.left, r.top, r.right, r.bottom]; })()")
    return r[0] >= 0 and r[1] >= 0 and r[2] <= vp["width"] and r[3] <= vp["height"], r


# --------------------------------------------------------------------------- draw-in / fade / motion

def test_first_load_draws_in(browser, base_url, shots):
    errors = []
    page = new_page(browser, errors=errors)
    page.goto(base_url)
    # name and tagline are there straight away, before any map is loaded
    assert page.locator("h1").inner_text() == "Jasper Zhang"
    assert page.locator(".hero > p").is_visible()
    page.wait_for_selector(".topo.is-drawing svg path", state="attached")
    # time from when drawing actually starts: on a cold load the page doesn't render (and the
    # animation clock doesn't start) until the render-blocking web-font stylesheet arrives
    page.wait_for_function("document.getAnimations().some(a => a.animationName === 'topo-draw' && a.currentTime >= 600)")
    mid = drawn_fraction(page)
    page.screenshot(path=shots / f"{browser.name}-1-draw-in-midway.png")
    page.wait_for_timeout(2200)
    done = drawn_fraction(page)
    page.screenshot(path=shots / f"{browser.name}-2-draw-in-finished.png")
    s = state(page)
    assert 0.05 < mid < 0.95, f"midway drawn fraction {mid:.2f}"
    assert done > 0.99, f"finished drawn fraction {done:.2f}"
    assert s["slug"] == WITH_PHOTO and s["paths"] > 0 and "elev." in s["tag"]
    assert errors == []


def test_reload_in_same_session_fades(browser, base_url, shots):
    page = new_page(browser)
    page.goto(base_url)
    page.wait_for_selector(".topo.is-drawing svg")
    page.reload()
    page.wait_for_selector(".topo svg")
    s = state(page)
    assert "is-fading" in s["cls"] and "is-drawing" not in s["cls"]
    assert s["slug"] == other(WITH_PHOTO)                      # never the same hike twice in a row
    page.wait_for_timeout(500)
    assert drawn_fraction(page) > 0.99
    page.screenshot(path=shots / f"{browser.name}-3-reload-fade.png")


def test_reduced_motion_is_static(browser, base_url, shots):
    page = new_page(browser, reduced_motion="reduce")
    page.goto(base_url)
    page.wait_for_selector(".topo svg path", state="attached")
    page.wait_for_timeout(100)
    s = state(page)
    anim = page.evaluate("getComputedStyle(document.querySelector('.topo svg path')).animationName")
    pulse = page.evaluate("getComputedStyle(document.querySelector('.topo-marker'), '::after').animationName")
    assert s["cls"] == "topo" and anim == "none" and pulse == "none"
    assert drawn_fraction(page) > 0.99                         # fully there immediately
    page.screenshot(path=shots / f"{browser.name}-4-reduced-motion.png")


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_color_scheme(browser, base_url, shots, scheme):
    """The site is dark-only for now: the hero must look right whatever the OS prefers."""
    page = new_page(browser, color_scheme=scheme, reduced_motion="reduce")
    page.goto(base_url)
    page.wait_for_selector(".topo svg path", state="attached")
    bg = page.evaluate("getComputedStyle(document.body).backgroundColor")
    line = page.evaluate("getComputedStyle(document.querySelector('.topo')).color")
    assert bg == "rgb(27, 58, 40)" and line == "rgb(243, 239, 226)"
    page.screenshot(path=shots / f"{browser.name}-5-os-{scheme}-mode.png")


# --------------------------------------------------------------------------- another hike

def test_another_hike_swaps_without_reload(browser, base_url, shots):
    page = new_page(browser)
    page.goto(base_url)
    page.wait_for_selector(".topo.is-drawing svg")
    page.evaluate("window.__sameDocument = true")
    before = state(page)
    page.click(".topo-another")
    page.wait_for_function(f"localStorage.getItem('topo:last') === {json.dumps(other(WITH_PHOTO))}")
    page.wait_for_timeout(200)
    after = state(page)
    assert page.evaluate("window.__sameDocument") is True       # no navigation happened
    assert after["slug"] != before["slug"] and "is-drawing" in after["cls"]
    assert after["tag"] != before["tag"]
    page.wait_for_timeout(2200)
    page.screenshot(path=shots / f"{browser.name}-6-another-hike.png")


# --------------------------------------------------------------------------- photo marker

def test_marker_mouse(browser, base_url, shots):
    page = new_page(browser)
    page.goto(base_url)
    page.wait_for_selector(".topo-marker:not([hidden])")
    page.wait_for_timeout(2300)                                 # let the draw-in finish for the screenshot
    page.hover(".topo-marker")
    page.wait_for_function("!document.querySelector('.topo-card').hidden")
    page.wait_for_function("document.querySelector('.topo-card img').complete")
    s = state(page)
    assert s["card"] and s["expanded"] == "true"
    assert page.get_attribute(".topo-marker", "aria-label") == "Photo taken at Garibaldi Lake"
    ok, r = card_on_screen(page, DESKTOP)
    assert ok, r
    page.screenshot(path=shots / f"{browser.name}-7-marker-card-desktop.png")
    page.click(".topo-marker")                                  # click doesn't close a hover-opened card
    assert state(page)["card"]
    page.mouse.move(40, 800)                                    # move away → closes
    page.wait_for_timeout(400)
    assert not state(page)["card"]


def test_marker_keyboard(browser, base_url):
    page = new_page(browser)
    page.goto(base_url)
    page.wait_for_selector(".topo-marker:not([hidden])")
    page.focus(".topo-another")
    page.keyboard.press("Shift+Tab")                            # marker comes right before the button
    assert page.evaluate("document.activeElement.className") == "topo-marker"
    page.wait_for_timeout(100)
    assert state(page)["card"]                                  # focus opens it
    page.keyboard.press("Escape")
    assert not state(page)["card"]
    assert page.evaluate("document.activeElement.className") == "topo-marker"
    page.keyboard.press("Enter")
    assert state(page)["card"]                                  # Enter toggles it back open
    page.keyboard.press("Tab")                                  # Tab moves into the card: its gallery link
    page.wait_for_timeout(50)
    assert page.evaluate("document.activeElement.closest('.topo-card') !== null")
    assert state(page)["card"]
    page.keyboard.press("Tab")                                  # tabbing out of the card closes it
    page.wait_for_timeout(50)
    assert page.evaluate("document.activeElement.className") == "topo-another"
    assert not state(page)["card"]


@pytest.mark.parametrize("vp", [MOBILE, {"width": 768, "height": 1024}, {"width": 1920, "height": 1080}],
                         ids=lambda v: f"{v['width']}x{v['height']}")
def test_marker_touch(browser, base_url, shots, vp):
    kw = {"viewport": vp, "has_touch": True}
    if browser.name == "chromium":
        kw["is_mobile"] = vp["width"] < 700                     # Firefox doesn't support is_mobile
    page = new_page(browser, **kw)
    page.goto(base_url)
    page.wait_for_selector(".topo-marker:not([hidden])")
    if vp is MOBILE:
        page.wait_for_timeout(2300)                             # let the draw-in finish for the screenshot
    page.tap(".topo-marker")
    page.wait_for_function("!document.querySelector('.topo-card').hidden")
    page.wait_for_function("document.querySelector('.topo-card img').complete")
    ok, r = card_on_screen(page, vp)
    assert ok, f"card off screen at {vp}: {r}"
    if vp is MOBILE:
        page.screenshot(path=shots / f"{browser.name}-8-marker-card-375px.png")
    page.touchscreen.tap(6, vp["height"] - 120)                 # tap outside → closes
    page.wait_for_timeout(100)
    assert not state(page)["card"]


def test_mobile_375(browser, base_url, shots):
    page = new_page(browser, viewport=MOBILE, reduced_motion="reduce")
    page.goto(base_url)
    page.wait_for_selector(".topo svg path", state="attached")
    s = state(page)
    assert s["marker"] and s["tag"]
    overflow = page.evaluate("document.documentElement.scrollWidth > document.documentElement.clientWidth")
    assert not overflow, "page scrolls sideways at 375px"
    page.screenshot(path=shots / f"{browser.name}-9-mobile-375px.png")


# --------------------------------------------------------------------------- readability

def _lum(rgb):
    c = np.asarray(rgb, float) / 255
    c = np.where(c <= 0.03928, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * c[..., 0] + 0.7152 * c[..., 1] + 0.0722 * c[..., 2]


def _contrast(a, b):
    hi, lo = max(a, b), min(a, b)
    return (hi + 0.05) / (lo + 0.05)


@pytest.mark.parametrize("vp", [DESKTOP, MOBILE, {"width": 768, "height": 1024}, {"width": 2560, "height": 1300}],
                         ids=lambda v: f"{v['width']}x{v['height']}")
@pytest.mark.parametrize("slug", SLUGS)
def test_text_readable_over_background(browser, base_url, vp, slug):
    """Hide the text, then find the brightest background pixel behind each text block
    and check the text colour's contrast against it (WCAG AAA is 7:1)."""
    page = new_page(browser, show=slug, viewport=vp, reduced_motion="reduce")
    page.goto(base_url)
    page.wait_for_selector(".topo svg path", state="attached")
    page.wait_for_timeout(100)
    for sel, colour in (("h1", "#f3efe2"), (".hero > p", "#bccfbd")):
        box = page.locator(sel).bounding_box()
        page.add_style_tag(content=f"{sel} {{ color: transparent !important; }}")
        png = page.screenshot(clip={"x": max(0, box["x"] - 8), "y": max(0, box["y"] - 8),
                                    "width": box["width"] + 16, "height": box["height"] + 16})
        bg = np.asarray(Image.open(io.BytesIO(png)).convert("RGB"))
        brightest = float(_lum(bg).max())
        text = float(_lum(np.array([int(colour[i:i + 2], 16) for i in (1, 3, 5)])))
        ratio = _contrast(text, brightest)
        assert ratio >= 7, f"{sel} on {slug} at {vp}: worst-case contrast {ratio:.1f}:1"


# --------------------------------------------------------------------------- failure modes

@pytest.mark.parametrize("what", ["manifest", "svg"])
def test_fails_quietly(browser, base_url, what):
    errors = []
    page = new_page(browser, errors=errors)
    pattern = "**/topo/manifest.json" if what == "manifest" else "**/topo/*.svg"
    page.route(pattern, lambda route: route.fulfill(status=404, body="not found"))
    page.goto(base_url)
    page.wait_for_timeout(800)
    s = state(page)
    assert s["paths"] == 0 and s["tag"] is None and not s["marker"]
    assert page.locator("h1").is_visible()
    # only the browser's own network log line for the 404 may appear, nothing from our script
    assert all("404" in e or "Failed to load" in e for e in errors), errors


def test_storage_unavailable(browser, base_url):
    errors = []
    ctx = browser.new_context(viewport=DESKTOP)
    _open_contexts.append(ctx)
    pin_manifest(ctx)
    ctx.add_init_script("""
        for (const k of ['localStorage', 'sessionStorage']) {
            Object.defineProperty(window, k, { get() { throw new DOMException('denied', 'SecurityError'); } });
        }""")
    page = ctx.new_page()
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(base_url)
    page.wait_for_selector(".topo.is-drawing svg path", state="attached")
    assert errors == []


# --------------------------------------------------------------------------- performance

FRAME_LOGGER = """
window.__frames = []; window.__longtasks = [];
(function tick(t) { window.__frames.push(t); requestAnimationFrame(tick); })(performance.now());
try {
    new PerformanceObserver(function (l) {
        l.getEntries().forEach(function (e) { window.__longtasks.push([e.startTime, e.duration]); });
    }).observe({ type: "longtask", buffered: true });
} catch (e) {}
"""
BUSY = "(() => { const t = performance.now(); let x = 0; for (let i = 0; i < 2e7; i++) x += i % 7; return performance.now() - t; })()"


def _measure_draw(browser, base_url, slug, rate):
    page = new_page(browser, show=slug)
    page.add_init_script(FRAME_LOGGER)
    cdp = page.context.new_cdp_session(page)
    cdp.send("Emulation.setCPUThrottlingRate", {"rate": rate})
    page.goto(base_url)
    page.wait_for_selector(".topo.is-drawing svg path", state="attached")
    start = page.evaluate("performance.now()")
    page.wait_for_timeout(2400)                       # the whole draw-in (~1.8 s) plus margin
    frames = page.evaluate(f"window.__frames.filter(t => t >= {start} && t <= {start} + 2000)")
    long_in_draw = page.evaluate(f"window.__longtasks.filter(([s, d]) => s + d > {start} && s < {start} + 2000)"
                                 ".map(([s, d]) => Math.round(d))")
    long_before = page.evaluate(f"window.__longtasks.filter(([s, d]) => s + d <= {start}).map(([s, d]) => Math.round(d))")
    busy = page.evaluate(BUSY)                        # proves the throttle is really applied
    d = np.diff(frames)
    return {"frames": len(frames), "p50": float(np.percentile(d, 50)), "p95": float(np.percentile(d, 95)),
            "max": float(d.max()), "long": int((d > 50).sum()), "lt_draw": long_in_draw,
            "lt_load": long_before, "busy": busy}


@pytest.mark.parametrize("slug", SLUGS)
def test_draw_in_under_4x_cpu_throttle(browser, base_url, shots, slug):
    if browser.name != "chromium":
        pytest.skip("CPU throttling is a Chromium DevTools feature")
    base = _measure_draw(browser, base_url, slug, 1)
    slow = _measure_draw(browser, base_url, slug, 4)
    line = lambda n, r: (f"{n}: {r['frames']} frames in 2 s · median {r['p50']:.1f} ms · p95 {r['p95']:.1f} ms · "
                         f"worst {r['max']:.1f} ms · long tasks during draw {r['lt_draw'] or 'none'} · "
                         f"before draw (page load) {r['lt_load'] or 'none'} · busy-loop {r['busy']:.0f} ms")
    paths = next(h for h in MANIFEST if h["slug"] == slug)
    with open(shots / "perf-cpu-throttle.txt", "a", encoding="utf-8") as f:
        f.write(f"{slug} ({paths['svg']})\n  {line('1x', base)}\n  {line('4x', slow)}\n")
    assert slow["busy"] > 2.5 * base["busy"], "CPU throttle didn't take effect"
    # smooth: 95% of frames at >= 30 fps, no hitch over 100 ms, no long task during the draw itself
    assert slow["p95"] <= 34 and slow["max"] <= 100 and not slow["lt_draw"], line("4x", slow)


# --------------------------------------------------------------------------- draw-in completeness

ONLY_LINES = ".topo-ui, header, h1, .hero > p, footer, .elev-labels { visibility: hidden !important; }"
ENGINES = [("chromium", None), ("firefox", None), ("chromium", "chrome"), ("chromium", "msedge")]


def _ink(png, bg):
    a = np.asarray(Image.open(io.BytesIO(png)).convert("L"), float)
    return a, int((np.abs(a - bg) > 6).sum())


@pytest.mark.parametrize("vp", [{"width": 2560, "height": 1300}, DESKTOP, MOBILE],
                         ids=lambda v: f"{v['width']}x{v['height']}")
@pytest.mark.parametrize("engine, channel", ENGINES, ids=lambda v: v or "bundled")
def test_draw_in_starts_empty_and_finishes_complete(pw, base_url, engine, channel, vp):
    """Regression: with pathLength + vector-effect:non-scaling-stroke, Chrome 158 sized the
    dashes in screen pixels, so whenever the map was drawn larger than its viewBox the lines
    started part-drawn and never finished. Compare against the static (reduced-motion) map."""
    try:
        b = getattr(pw, engine).launch(**({"channel": channel} if channel else {}))
    except Exception as e:
        pytest.skip(f"{channel or engine} not installed: {e}")
    try:
        static_ctx = b.new_context(viewport=vp, reduced_motion="reduce")
        _open_contexts.append(static_ctx)
        pin_manifest(static_ctx)
        page = static_ctx.new_page()
        page.goto(base_url)
        page.wait_for_selector(".topo svg path", state="attached")
        page.add_style_tag(content=ONLY_LINES)
        page.wait_for_timeout(200)
        png = page.screenshot()
        bg = float(np.median(np.asarray(Image.open(io.BytesIO(png)).convert("L"))))
        static, total = _ink(png, bg)
        slug = page.evaluate("localStorage.getItem('topo:last')")

        ctx = b.new_context(viewport=vp)
        _open_contexts.append(ctx)
        pin_manifest(ctx)
        ctx.add_init_script(f"""try {{ localStorage.setItem('topo:last', {json.dumps(other(slug))}); }} catch (e) {{}}
            document.addEventListener('DOMContentLoaded', () => {{
                const s = document.createElement('style'); s.textContent = {json.dumps(ONLY_LINES)};
                document.head.appendChild(s); }});""")
        page = ctx.new_page()
        page.goto(base_url)
        page.wait_for_selector(".topo.is-drawing svg path", state="attached")
        # freeze the draw-in at t = 0 for the "nothing visible yet" check (a screenshot can take
        # longer than the first frames), then let it run
        draw = "document.getAnimations().filter(a => a.animationName === 'topo-draw')"
        page.evaluate(f"{draw}.forEach(a => {{ a.pause(); a.currentTime = 0; }})")
        _, start = _ink(page.screenshot(), bg)
        page.evaluate(f"{draw}.forEach(a => a.play())")
        page.wait_for_timeout(2400)
        done, _ = _ink(page.screenshot(), bg)
        assert start / total < 0.10, f"{start / total:.0%} of the lines were visible before the draw-in started"
        differing = float((np.abs(done - static) > 6).mean())
        assert differing < 0.002, f"finished draw-in differs from the static map in {differing:.2%} of pixels"
    finally:
        b.close()


# --------------------------------------------------------------------------- photo card layout

CARD_LAYOUT = """() => {
  const R = e => { const b = e.getBoundingClientRect(); return [b.left, b.top, b.right, b.bottom]; };
  const hit = (a, b) => a[0] < b[2] && a[2] > b[0] && a[1] < b[3] && a[3] > b[1];
  const glyphs = s => { const r = document.createRange(); r.selectNodeContents(document.querySelector(s)); return R(r); };
  const card = document.querySelector('.topo-card'), img = card.querySelector('img'), c = R(card);
  const t = R(document.querySelector('.topo-tag'));
  let tagOnTop = false;                                   // where card and tag overlap, the card must win
  for (let x = Math.max(c[0] + 12, t[0]); x < Math.min(c[2] - 12, t[2]); x += 6)
    for (let y = Math.max(c[1], t[1]); y < Math.min(c[3] - 2, t[3]); y += 3) {
      const e = document.elementFromPoint(x, y); if (e && e.closest('.topo-tag')) tagOnTop = true; }
  return { rect: c, shape: (img.clientWidth / img.clientHeight) / (img.naturalWidth / img.naturalHeight),
           coversText: hit(c, glyphs('h1')) || hit(c, glyphs('.hero > p')),
           coversMarker: hit(c, R(document.querySelector('.topo-marker'))), tagOnTop,
           gapToMarker: (() => { const m = R(document.querySelector('.topo-marker'));
               const dx = Math.max(0, m[0] - c[2], c[0] - m[2]), dy = Math.max(0, m[1] - c[3], c[1] - m[3]);
               return Math.hypot(dx, dy); })() };
}"""


@pytest.mark.parametrize("vp", [DESKTOP, MOBILE, {"width": 768, "height": 1024}, {"width": 2560, "height": 1300},
                                {"width": 844, "height": 390}], ids=lambda v: f"{v['width']}x{v['height']}")
def test_photo_card_shows_whole_photo_beside_marker(browser, base_url, shots, vp):
    touch = vp["width"] < 1000
    page = new_page(browser, viewport=vp, reduced_motion="reduce", has_touch=touch)
    page.goto(base_url)
    page.wait_for_selector(".topo-marker:not([hidden])")
    page.wait_for_timeout(3000)                                   # the photo preloads once the draw-in is done (~2.2 s)
    b = page.locator(".topo-marker").bounding_box()
    x, y = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
    (page.touchscreen.tap if touch else page.mouse.move)(x, y)
    page.wait_for_function("!document.querySelector('.topo-card').hidden && document.querySelector('.topo-card img').complete")
    page.wait_for_timeout(100)
    k = page.evaluate(CARD_LAYOUT)
    assert abs(k["shape"] - 1) < 0.02, "the card crops the photo"
    assert k["rect"][0] >= 0 and k["rect"][1] >= 0 and k["rect"][2] <= vp["width"] and k["rect"][3] <= vp["height"], k["rect"]
    portrait = vp["width"] <= 700 or vp["width"] <= vp["height"]
    if portrait:
        # phones / upright tablets: right beside the marker, like on a monitor (may cover the name)
        assert k["gapToMarker"] <= 24, f"card is {k['gapToMarker']:.0f}px from the marker"
    else:
        assert not k["coversText"], "the card covers the name or tagline"
    assert not k["coversMarker"], "the card covers the marker"
    assert not k["tagOnTop"], "the coordinate tag is drawn over the card"


def test_photo_card_caption_links_to_gallery(browser, base_url):
    page = new_page(browser)
    page.goto(base_url)
    page.wait_for_selector(".topo-marker:not([hidden])")
    page.wait_for_timeout(3000)                                   # let the photo preload so the card has its final size
    b = page.locator(".topo-marker").bounding_box()
    page.mouse.move(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2)
    page.wait_for_function("!document.querySelector('.topo-card').hidden")
    page.wait_for_timeout(300)                                    # let the card's short opening animation finish
    link = page.locator(".topo-card figcaption a")
    assert link.get_attribute("href") == "gallery-garibaldi-lake.html"
    assert link.inner_text().startswith("Garibaldi Lake")
    # moving from the marker onto the card keeps it open, so the link can be clicked
    lb = link.bounding_box()
    page.mouse.move(lb["x"] + 4, lb["y"] + lb["height"] / 2, steps=8)
    page.wait_for_timeout(300)
    assert page.evaluate("!document.querySelector('.topo-card').hidden")
