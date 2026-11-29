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
        assert sorted(c["href"] for c in cards) == GALLERIES and len(cards) == 4
        page.evaluate("document.querySelectorAll('img').forEach(i => i.loading = 'eager')")
        page.wait_for_function("[...document.images].every(i => i.complete)")
        assert _images_loaded(page)
        assert page.locator(".prose p").count() >= 1          # the intro writing
        assert _menu(page) == ["projects.html", "photography.html", "contact.html"]   # galleries aren't in the menu
        assert errors == []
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
        assert page.locator(".prose p").count() >= 1                       # the description
        page.evaluate("document.querySelectorAll('img').forEach(i => i.loading = 'eager')")
        page.wait_for_function("[...document.images].every(i => i.complete)")
        assert page.locator(".photo-collection img").count() >= 1 and _images_loaded(page)
        assert _menu(page) == ["projects.html", "photography.html", "contact.html"]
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
