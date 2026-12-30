"""Photography page, gallery pages and the menu, in Chromium and Firefox."""
import re

import pytest

from conftest import REPO

GALLERIES = sorted(p.name for p in REPO.glob("gallery-*.html"))


def _open(browser, url, **kw):
    ctx = browser.new_context(**({"viewport": {"width": 1440, "height": 900}} | kw))
    page = ctx.new_page()
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(url, wait_until="networkidle")
    return ctx, page, errors


def _images_loaded(page):
    return page.evaluate("[...document.images].every(i => i.complete && i.naturalWidth > 0)")


def _menu(page):
    return page.evaluate("[...document.querySelectorAll('header nav a')].map(a => a.getAttribute('href'))")


def test_photography_page_lists_every_gallery(browser, base_url):
    ctx, page, errors = _open(browser, base_url + "photography.html")
    try:
        cards = page.evaluate("""[...document.querySelectorAll('.gallery-card')].map(a => ({
            href: a.getAttribute('href'), title: a.querySelector('.gallery-card-title').textContent.trim() }))""")
        assert sorted(c["href"] for c in cards) == GALLERIES
        page.evaluate("document.querySelectorAll('img').forEach(i => i.loading = 'eager')")
        page.wait_for_function("[...document.images].every(i => i.complete)")
        assert _images_loaded(page)
        assert _menu(page) == ["projects.html", "photography.html"]   # galleries aren't in the menu
        assert errors == []
    finally:
        ctx.close()


def test_gallery_covers(browser, base_url):
    """Every cover is the same 3:4 box showing its whole photo, title and arrow; hovering darkens it."""
    ctx, page, _ = _open(browser, base_url + "photography.html")
    try:
        page.evaluate("document.querySelectorAll('img').forEach(i => i.loading = 'eager')")
        page.wait_for_function("[...document.images].every(i => i.complete)")
        for w, h, nw, nh in page.evaluate("""[...document.querySelectorAll('.gallery-card img')].map(
                i => [i.clientWidth, i.clientHeight, i.naturalWidth, i.naturalHeight])"""):
            assert abs(w / h - 3 / 4) < 0.01 and abs(nw / nh - 3 / 4) < 0.01
        card = page.locator(".gallery-card").first
        title = card.locator(".gallery-card-title")
        assert title.is_visible() and title.evaluate("e => getComputedStyle(e).opacity") == "1"
        assert "\u2192" in title.evaluate("e => getComputedStyle(e, '::after').content")
        assert page.locator(".photo-galleries h2").inner_text() == "Galleries"
        shade = "e => getComputedStyle(e.querySelector('img')).filter"
        assert card.evaluate(shade) == "none"
        card.hover()
        page.wait_for_timeout(400)
        assert card.evaluate(shade) == "brightness(0.7)"
    finally:
        ctx.close()


@pytest.mark.parametrize("motion,width,src", [
    ("no-preference", 1440, "grasslands.mp4"), ("no-preference", 375, "grasslands-small.mp4"), ("reduce", 1440, "")])
def test_photography_banner_video(browser, base_url, motion, width, src):
    """The title sits over a silent looping video; reduced motion gets only the still poster."""
    ctx = browser.new_context(viewport={"width": width, "height": 900}, reduced_motion=motion)
    page = ctx.new_page()
    requested = []          # checked by request: Playwright's Chromium has no H.264 decoder
    page.on("request", lambda r: requested.append(r.url.rsplit("/", 1)[-1]))
    page.goto(base_url + "photography.html", wait_until="load")
    try:
        page.wait_for_timeout(500)
        v = page.locator(".photo-banner video")
        assert v.evaluate("v => v.muted && v.loop && v.autoplay && v.hasAttribute('playsinline') && !v.controls")
        assert {r for r in requested if r.endswith(".mp4")} == ({src} if src else set())
        assert "grasslands-poster.webp" in requested
        vb, h1 = v.bounding_box(), page.locator("h1").bounding_box()
        assert vb["width"] == page.evaluate("document.documentElement.clientWidth")
        assert vb["y"] < h1["y"] and h1["y"] + h1["height"] <= vb["y"] + vb["height"] + 1
    finally:
        ctx.close()


@pytest.mark.parametrize("gallery", GALLERIES)
def test_gallery_page(browser, base_url, gallery):
    ctx, page, errors = _open(browser, base_url + gallery)
    try:
        back = page.locator(".back-link")
        assert back.get_attribute("href") == "photography.html"
        bb, main = back.bounding_box(), page.locator("main").bounding_box()
        h1 = page.locator("h1").bounding_box()
        assert bb["y"] < h1["y"] and abs(bb["x"] - h1["x"]) < 2            # top left, above the title
        title = page.locator("h1").inner_text()
        ctx2, ph, _ = _open(browser, base_url + "photography.html")
        card_title = ph.locator(f'.gallery-card[href="{gallery}"] .gallery-card-title').inner_text()
        ctx2.close()
        assert title == card_title
        page.evaluate("document.querySelectorAll('img').forEach(i => i.loading = 'eager')")
        page.wait_for_function("[...document.images].every(i => i.complete)")
        assert page.locator(".photo-collection img").count() >= 1 and _images_loaded(page)
        assert _menu(page) == ["projects.html", "photography.html"]
        assert page.get_attribute('header nav a[href="photography.html"]', "aria-current")  # Photography highlighted
        back.click()
        page.wait_for_url(re.compile(r"photography\.html$"))
        assert errors == []
    finally:
        ctx.close()


@pytest.mark.parametrize("path", ["photography.html"] + GALLERIES)
def test_no_sideways_scroll_on_phones(browser, base_url, path):
    ctx, page, _ = _open(browser, base_url + path, viewport={"width": 375, "height": 740})
    try:
        assert not page.evaluate("document.documentElement.scrollWidth > document.documentElement.clientWidth")
    finally:
        ctx.close()


def test_hero_galleries_exist():
    """Every gallery a hike links to (topo/manifest.json) is a real page."""
    import json
    for h in json.loads((REPO / "topo" / "manifest.json").read_text(encoding="utf-8")):
        if "gallery" in h:
            assert (REPO / h["gallery"]).is_file(), h


def _lightbox_open(page):
    return page.evaluate("!!document.querySelector('.lightbox')?.open")


def test_photography_and_gallery_corners_are_square(browser, base_url):
    ctx, page, _ = _open(browser, base_url + "photography.html")
    try:
        assert page.evaluate("getComputedStyle(document.querySelector('.gallery-card')).borderRadius") == "0px"
        page.goto(base_url + GALLERIES[0], wait_until="networkidle")
        assert page.evaluate("getComputedStyle(document.querySelector('.photo-collection img')).borderRadius") == "0px"
    finally:
        ctx.close()


def test_gallery_lightbox(browser, base_url):
    """Click a photo: it's enlarged with its title; arrows/keys step through; Esc, X, or a click beside it closes."""
    ctx = browser.new_context(viewport={"width": 1440, "height": 900})
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))

    def three_photos(route):        # galleries have one photo for now; give this one three
        html = route.fetch().text()
        fig = re.search(r"<figure>.*?</figure>", html, re.S).group(0)
        figs = [fig.replace('data-title=""', f'data-title="Photo {n}"') for n in (1, 2, 3)]
        route.fulfill(body=html.replace(fig, "".join(figs)), content_type="text/html")

    page.route("**/" + GALLERIES[0], three_photos)
    page.goto(base_url + GALLERIES[0], wait_until="networkidle")
    try:
        title = page.locator(".lightbox-title")
        imgs = page.locator(".photo-collection img")
        imgs.nth(1).click()
        assert _lightbox_open(page) and title.inner_text() == "Photo 2"
        big = page.locator(".lightbox-img").bounding_box()
        assert abs(big["x"] + big["width"] / 2 - 720) < 2                      # centred
        assert title.bounding_box()["y"] > big["y"] + big["height"]            # title below the photo
        page.click(".lightbox-next"); assert title.inner_text() == "Photo 3"
        page.click(".lightbox-next"); assert title.inner_text() == "Photo 1"   # wraps around
        page.click(".lightbox-prev"); assert title.inner_text() == "Photo 3"
        page.keyboard.press("ArrowLeft"); assert title.inner_text() == "Photo 2"
        page.keyboard.press("ArrowRight"); assert title.inner_text() == "Photo 3"
        page.click(".lightbox-img"); assert _lightbox_open(page)               # clicking the photo keeps it open
        page.keyboard.press("Escape"); assert not _lightbox_open(page)
        imgs.nth(0).click(); page.click(".lightbox-close"); assert not _lightbox_open(page)
        imgs.nth(0).click()
        page.mouse.click(720, 20); assert _lightbox_open(page)                 # above the photo: stays open
        page.click(".lightbox-title"); assert _lightbox_open(page)             # below it: stays open
        big = page.locator(".lightbox-img").bounding_box()
        page.mouse.click(big["x"] - 40, 200); assert not _lightbox_open(page)  # to its left: closes
        imgs.nth(0).click()
        page.mouse.click(big["x"] + big["width"] + 40, 200); assert not _lightbox_open(page)   # to its right
        imgs.nth(0).focus(); page.keyboard.press("Enter"); assert _lightbox_open(page)    # keyboard opens it too
        assert errors == []
    finally:
        ctx.close()


def test_lightbox_hides_arrows_with_one_photo(browser, base_url):
    ctx, page, _ = _open(browser, base_url + GALLERIES[0])
    try:
        page.locator(".photo-collection img").first.click()
        assert _lightbox_open(page)
        assert page.locator(".lightbox-title").inner_text() == ""            # no title set: none shown
        assert not page.locator(".lightbox-next").is_visible() and page.locator(".lightbox-close").is_visible()
    finally:
        ctx.close()


PAGES = sorted(p.name for p in REPO.glob("*.html"))


@pytest.mark.parametrize("path", PAGES)
def test_footer_contacts(browser, base_url, path):
    """Every page: copyright on the left, a copy-email button, then GitHub and LinkedIn icons (new tabs) at the bottom right."""
    ctx, page, _ = _open(browser, base_url + path)
    try:
        assert not (REPO / "contact.html").exists() and page.locator('a[href*="contact.html"], a[href*="resume"]').count() == 0
        email = page.locator("footer button.footer-email")
        li = page.locator('footer a[href*="linkedin.com"]')
        assert email.count() == 1 and li.count() == 1
        assert li.get_attribute("target") == "_blank" and "noopener" in li.get_attribute("rel")
        assert li.locator("svg").count() == 1 and li.inner_text().strip() == ""         # an icon, not text
        gh = page.locator('footer a[href="https://github.com/jsprzhng"]')
        assert gh.get_attribute("target") == "_blank" and "noopener" in gh.get_attribute("rel")
        assert gh.locator("svg").count() == 1 and "GitHub" in gh.get_attribute("aria-label")
        foot = page.locator("footer .wrap").bounding_box()
        lb = li.bounding_box()
        assert abs((lb["x"] + lb["width"]) - (foot["x"] + foot["width"] - 24)) < 6   # flush right (24px padding)
        assert email.bounding_box()["x"] < gh.bounding_box()["x"] < lb["x"]
        assert abs(gh.bounding_box()["y"] - lb["y"]) < 1                               # side by side
        assert email.inner_text().strip() == "email" and email.locator("svg").count() == 1
        assert "@" not in page.locator("footer").inner_text()                          # address isn't shown
        page.evaluate("navigator.clipboard.writeText = t => (window.__copied = t, Promise.resolve())")
        email.click()
        assert email.inner_text().strip() == "copied"
        assert page.evaluate("window.__copied") == email.get_attribute("data-email") == "jasper.zhang@uwaterloo.ca"
        page.wait_for_function("document.querySelector('.footer-email').innerText.trim() === 'email'", timeout=4000)
    finally:
        ctx.close()


TEMPLATE_TEXT = ["Project One", "A short description of", "This is where you write", "A second paragraph",
                 'data-title="Photo title"', "Untitled", "lorem ipsum"]


@pytest.mark.parametrize("path", PAGES + ["gallery.js", "main.js", "hero-topo.js"])
def test_no_template_text(path):
    text = (REPO / path).read_text(encoding="utf-8").lower()
    assert [t for t in TEMPLATE_TEXT if t.lower() in text] == []


@pytest.mark.parametrize("width", [1440, 375])
def test_watisempty_slider(browser, base_url, width):
    """The video and four screenshots side by side, all the same size; arrows and keys scroll the strip."""
    ctx, page, errors = _open(browser, base_url + "projects.html", viewport={"width": width, "height": 900})
    try:
        slider = page.locator("#watisempty .slider")
        slider.scroll_into_view_if_needed()
        media = slider.locator("video, img")
        assert media.evaluate_all("m => m.map(e => e.getAttribute('src').split('/').pop())") == [
            "watisempty.mp4", *(f"watisempty-{n}.webp" for n in range(1, 5))]
        assert len({(round(b["width"]), round(b["height"])) for b in (media.nth(n).bounding_box() for n in range(5))}) == 1

        boxes = [media.nth(n).bounding_box() for n in range(5)]
        assert len({round(b["y"]) for b in boxes}) == 1
        assert all(0 < b["x"] - (a["x"] + a["width"]) < 20 for a, b in zip(boxes, boxes[1:]))
        assert boxes[1]["x"] < slider.bounding_box()["x"] + slider.bounding_box()["width"]    # more than one in view

        def at(x):          # the strip has scrolled to x
            page.wait_for_function("x => Math.abs(document.querySelector('.slider-track').scrollLeft - x) < 1.5", arg=x)
        end = page.evaluate("(t => t.scrollWidth - t.clientWidth)(document.querySelector('.slider-track'))")
        prev, nxt = slider.get_by_label("Previous"), slider.get_by_label("Next")
        assert prev.get_attribute("aria-disabled") == "true"
        presses = 0
        while nxt.get_attribute("aria-disabled") == "false":
            nxt.click()
            presses += 1
            if nxt.get_attribute("aria-disabled") == "false":       # a slide is centred, clear of the arrows' fades
                page.wait_for_function("""() => {
                    const mid = e => { const r = e.getBoundingClientRect(); return (r.left + r.right) / 2; };
                    const t = document.querySelector('.slider-track');
                    return t.scrollLeft > 0 && [...t.children].some(s => Math.abs(mid(s) - mid(t)) < 1.5); }""")
        at(end)
        assert presses == (2 if width == 1440 else 4)
        last, card = media.nth(4).bounding_box(), slider.bounding_box()
        assert last["x"] + last["width"] <= card["x"] + card["width"]                          # last one fully shown
        page.wait_for_function("[...document.querySelectorAll('#watisempty img')].every(i => i.complete && i.naturalWidth === 720)")
        for _ in range(presses):            # quick presses add up
            page.keyboard.press("ArrowLeft")
        at(0)
        assert prev.get_attribute("aria-disabled") == "true"
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert errors == []
    finally:
        ctx.close()


def test_watisempty_pause_button(browser, base_url):
    """Hidden until the video is hovered, in the middle of it; the card is trimmed evenly round the slides."""
    ctx, page, _ = _open(browser, base_url + "projects.html")
    try:
        slider = page.locator("#watisempty .slider")
        slider.scroll_into_view_if_needed()
        video, btn = slider.locator("video"), slider.locator(".slider-play")
        s, v, b = (e.bounding_box() for e in (slider, video, btn))
        assert abs((v["y"] - s["y"]) - (s["y"] + s["height"] - v["y"] - v["height"])) < 1.5
        for pos, size in (("x", "width"), ("y", "height")):
            assert abs(v[pos] + v[size] / 2 - b[pos] - b[size] / 2) < 1.5
        opacity = "o => getComputedStyle(document.querySelector('.slider-play')).opacity === o"
        # (This Chromium can't decode H.264, so only check it starts hidden where the video can play.)
        page.mouse.move(0, 0)
        if page.evaluate("document.createElement('video').canPlayType('video/mp4; codecs=\"avc1.640020\"')"):
            page.wait_for_function(opacity, arg="0")
        video.hover(position={"x": 40, "y": 60})
        page.wait_for_function(opacity, arg="1")
    finally:
        ctx.close()


def test_projects_page(browser, base_url):
    ctx, page, errors = _open(browser, base_url + "projects.html")
    try:
        assert page.locator(".project h2").all_inner_texts() == ["Detachable Rear Wheel Cover", "WATisEmpty"]
        summary, link = page.locator("#watisempty .project-summary"), page.locator("#watisempty .project-link a")
        assert page.locator(".project-summary").evaluate_all(                     # each description is one line
            "all => all.length === 2 && all.every(e => e.offsetHeight < 1.9 * parseFloat(getComputedStyle(e).fontSize))")
        assert link.bounding_box()["y"] > summary.bounding_box()["y"] + summary.bounding_box()["height"] - 1
        assert link.inner_text() == "GitHub" and link.get_attribute("target") == "_blank"
        assert link.get_attribute("href") == "https://github.com/jsprzhng/WATisEmpty"
        assert page.locator("#wheel-cover img").evaluate("i => i.complete && i.naturalWidth > 0 && Math.abs(i.clientWidth / i.clientHeight - 16 / 9) < .01")
        assert "coming soon" not in page.locator("main").inner_text().lower()
        above, rule, below = page.evaluate("""['#wheel-cover .project-summary', '#watisempty', '#watisempty h2'].map(
            (s, i) => document.querySelector(s).getBoundingClientRect()[i ? 'top' : 'bottom'])""")
        assert abs((rule - above) - (below - rule)) < 2                       # the line is midway between projects
        first, second = (page.locator(".project").nth(n).bounding_box() for n in (0, 1))
        assert second["y"] > first["y"] + first["height"] - 1                 # one after another, not side by side
        assert _menu(page) == ["projects.html", "photography.html"] and errors == []
    finally:
        ctx.close()
