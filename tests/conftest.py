"""Browser tests for the site (Playwright, Chromium + Firefox).

Run from the repo root:  .venv/Scripts/python.exe -m pytest tests -v
Screenshots of each check are written to test-screenshots/.
"""
import functools
import os
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SHOTS = REPO / "test-screenshots"
# Playwright's browsers live inside the project (git-ignored), not in the user profile.
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(REPO / ".cache" / "ms-playwright"))

from playwright.sync_api import sync_playwright  # noqa: E402  (needs the env var above)


class _Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


@pytest.fixture(scope="session")
def base_url():
    handler = functools.partial(_Quiet, directory=str(REPO))
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}/"
    srv.shutdown()


@pytest.fixture(scope="session")
def pw():
    with sync_playwright() as p:
        yield p


@pytest.fixture(scope="session", params=["chromium", "firefox"])
def browser(request, pw):
    b = getattr(pw, request.param).launch()
    b.name = request.param
    yield b
    b.close()


@pytest.fixture(scope="session")
def shots():
    SHOTS.mkdir(exist_ok=True)
    return SHOTS
