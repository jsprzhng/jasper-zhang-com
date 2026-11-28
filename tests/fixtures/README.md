# Test fixtures

`topo/` holds two frozen hike maps (Garibaldi Lake and Joffre Lakes, built from public
elevation data, with a generated placeholder photo). The browser tests in `tests/test_hero.py`
serve these in place of the site's real `topo/` files, so the tests don't change when hikes are
added to or removed from the live rotation.
