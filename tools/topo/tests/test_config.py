import pytest
from PIL import Image

from tools.topo import config
from tools.topo.config import ConfigError, load
from tools.topo.photo import GPS_IFD, read_gps


@pytest.fixture
def hikes(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "HIKES_DIR", tmp_path)
    (tmp_path / "photos").mkdir()

    def write(text, slug="test-hike"):
        p = tmp_path / f"{slug}.yaml"
        p.write_text(text, encoding="utf-8")
        return p
    write.dir = tmp_path
    return write


def jpeg(path, gps=None):
    im = Image.new("RGB", (40, 30), "green")
    exif = Image.Exif()
    if gps:
        lat, lon = gps
        def dms(v):
            v = abs(v); d = int(v); m = int((v - d) * 60); s = (v - d - m / 60) * 3600
            return (float(d), float(m), round(s, 4))
        exif.get_ifd(GPS_IFD).update({1: "N" if lat >= 0 else "S", 2: dms(lat),
                                      3: "E" if lon >= 0 else "W", 4: dms(lon)})
    im.save(path, exif=exif)
    return path


def test_defaults(hikes):
    h = load(hikes("name: Garibaldi Lake\ncenter: { lat: 49.933, lon: -123.03 }\n"))
    assert h.location == "center" and h.span_km == 8 and h.interval_m is None
    assert h.target_lines == 40 and h.aspect == pytest.approx(16 / 9) and h.source == "copernicus"
    assert h.in_rotation is True and h.warnings == []


def test_missing_location(hikes):
    with pytest.raises(ConfigError, match="no location given"):
        load(hikes("name: X\n"))


def test_missing_name(hikes):
    with pytest.raises(ConfigError, match="`name` is required"):
        load(hikes("center: { lat: 49.9, lon: -123 }\n"))


def test_latitude_out_of_range_suggests_swap(hikes):
    with pytest.raises(ConfigError, match="swapped"):
        load(hikes("name: X\ncenter: { lat: -123.03, lon: 49.93 }\n"))


def test_swapped_but_valid_range_warns_not_fixes(hikes):
    # Algonquin Park (45.6, -78.4) written longitude-first: both values are valid
    # latitudes, so the range check can't catch it; the region check warns instead.
    h = load(hikes("name: X\ncenter: { lat: -78.4, lon: 45.6 }\n"))
    assert h.center == {"lat": -78.4, "lon": 45.6}
    assert any("swapping lat and lon" in w for w in h.warnings)


def test_far_outside_region_warns(hikes):
    h = load(hikes("name: X\ncenter: { lat: 46.5, lon: 8.0 }\n"))   # the Alps
    assert any("far outside the expected region" in w for w in h.warnings)


def test_precedence_bbox_over_center(hikes):
    h = load(hikes("name: X\ncenter: { lat: 49.9, lon: -123 }\n"
                   "bbox: { west: -123.1, south: 49.88, east: -122.96, north: 49.98 }\n"))
    assert h.location == "bbox" and any("precedence" in w for w in h.warnings)


def test_bad_bbox_order(hikes):
    with pytest.raises(ConfigError, match="south .* less than north"):
        load(hikes("name: X\nbbox: { west: -123.1, south: 49.98, east: -122.96, north: 49.88 }\n"))


def test_gpx_missing_file(hikes):
    with pytest.raises(ConfigError, match="GPX file not found"):
        load(hikes("name: X\ngpx: gpx/nope.gpx\n"))


def test_photo_with_gps_sets_marker(hikes):
    jpeg(hikes.dir / "photos" / "g.jpg", gps=(49.9312, -123.0251))
    assert read_gps(hikes.dir / "photos" / "g.jpg") == pytest.approx({"lat": 49.9312, "lon": -123.0251}, abs=1e-4)
    h = load(hikes("name: X\ncenter: { lat: 49.933, lon: -123.03 }\nphoto: photos/g.jpg\n"))
    assert h.marker_from == "exif" and h.marker["lat"] == pytest.approx(49.9312, abs=1e-4)


def test_photo_without_gps_warns_and_skips_marker(hikes):
    jpeg(hikes.dir / "photos" / "nogps.jpg")
    h = load(hikes("name: X\ncenter: { lat: 49.933, lon: -123.03 }\nphoto: photos/nogps.jpg\n"))
    assert h.marker is None and any("no GPS data" in w for w in h.warnings)


def test_marker_overrides_exif(hikes):
    jpeg(hikes.dir / "photos" / "g.jpg", gps=(49.0, -123.0))
    h = load(hikes("name: X\ncenter: { lat: 49.933, lon: -123.03 }\nphoto: photos/g.jpg\n"
                   "marker: { lat: 49.93, lon: -123.02 }\n"))
    assert h.marker == {"lat": 49.93, "lon": -123.02} and h.marker_from == "config"


def test_repo_relative_photo_path(hikes, monkeypatch):
    monkeypatch.setattr(config, "REPO", hikes.dir.parent)
    jpeg(hikes.dir / "photos" / "g.jpg", gps=(49.93, -123.02))
    h = load(hikes(f"name: X\ncenter: {{ lat: 49.933, lon: -123.03 }}\nphoto: {hikes.dir.name}/photos/g.jpg\n"))
    assert h.photo.name == "g.jpg"


@pytest.mark.parametrize("line, msg", [
    ("source: srtm", "`source` must be one of"),
    ('aspect: "wide"', "`aspect` must look like"),
    ("span_km: 0", "greater than 0"),
    ("in_rotation: maybe", "true or false"),
])
def test_bad_options(hikes, line, msg):
    with pytest.raises(ConfigError, match=msg):
        load(hikes(f"name: X\ncenter: {{ lat: 49.9, lon: -123 }}\n{line}\n"))


def test_bad_slug(hikes):
    with pytest.raises(ConfigError, match="should be a slug"):
        load(hikes("name: X\ncenter: { lat: 49.9, lon: -123 }\n", slug="Garibaldi Lake"))


def test_real_configs_load():
    for p in config.all_configs():
        load(p)


def test_gallery_link(hikes, monkeypatch):
    monkeypatch.setattr(config, "REPO", hikes.dir)
    (hikes.dir / "gallery-x.html").write_text("<html></html>", encoding="utf-8")
    h = load(hikes("name: X\ncenter: { lat: 49.9, lon: -123 }\ngallery: gallery-x.html\n"))
    assert h.gallery == "gallery-x.html" and h.warnings == []
    h = load(hikes("name: X\ncenter: { lat: 49.9, lon: -123 }\ngallery: gallery-missing.html\n"))
    assert h.gallery is None and any("doesn't exist" in w for w in h.warnings)
