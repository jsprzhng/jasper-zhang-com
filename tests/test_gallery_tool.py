"""tools/gallery.py: photos dropped in photos-to-add/<gallery>/ join that gallery, cleaned."""
import shutil

from PIL import Image

from conftest import REPO
from tools import gallery


def _repo(tmp_path):
    shutil.copy(REPO / "gallery-crown-mountain.html", tmp_path)
    (tmp_path / "images/galleries/crown-mountain").mkdir(parents=True)
    shutil.copy(REPO / "images/galleries/crown-mountain/crown-mountain-1.webp", tmp_path / "images/galleries/crown-mountain")
    return tmp_path


def _photo_with_gps(path, size=(4000, 3000)):
    im = Image.new("RGB", size, (90, 120, 80))
    exif = Image.Exif()
    exif[0x010F] = "CameraMaker"
    exif[0x8825] = {1: "N", 2: (49.0, 24.0, 35.0), 3: "W", 4: (123.0, 5.0, 31.0)}   # GPS
    im.save(path, "JPEG", exif=exif)


def test_adds_a_clean_resized_copy_and_a_figure(tmp_path):
    repo = _repo(tmp_path)
    gallery.run(repo)                                                    # first run makes the folders
    inbox = repo / "photos-to-add/crown-mountain"
    assert inbox.is_dir()
    _photo_with_gps(inbox / "b.jpg")
    _photo_with_gps(inbox / "a.jpg", size=(3000, 4000))
    rep = gallery.run(repo)
    assert rep.problems == [] and len(rep.added) == 2

    out = repo / "images/galleries/crown-mountain"
    with Image.open(out / "crown-mountain-2.webp") as im:               # a.jpg first (by name), tall
        assert im.size == (1200, 1600) and not im.getexif() and "exif" not in im.info and "icc_profile" not in im.info
    with Image.open(out / "crown-mountain-3.webp") as im:
        assert im.size == (1600, 1200) and not im.getexif()

    page = (repo / "gallery-crown-mountain.html").read_text(encoding="utf-8")
    srcs = [f"images/galleries/crown-mountain/crown-mountain-{n}.webp" for n in (1, 2, 3)]
    assert [page.index(s) for s in srcs] == sorted(page.index(s) for s in srcs)   # appended in order
    assert '<img data-title="" src="images/galleries/crown-mountain/crown-mountain-2.webp" alt="A photo from Crown Mountain" width="1200" height="1600"' in page
    assert page.count("<figure>") == 3 and page.index(srcs[2]) < page.index("</main>")

    assert not list(inbox.iterdir())                                     # originals moved aside
    assert sorted(p.name for p in (repo / "photos-to-add/added/crown-mountain").iterdir()) == ["a.jpg", "b.jpg"]
    assert gallery.run(repo).added == []                                 # running again adds nothing


def test_reports_unknown_galleries_and_unsupported_files(tmp_path):
    repo = _repo(tmp_path)
    (repo / "photos-to-add/no-such-gallery").mkdir(parents=True)
    _photo_with_gps(repo / "photos-to-add/no-such-gallery/x.jpg")
    (repo / "photos-to-add/crown-mountain").mkdir(parents=True)
    (repo / "photos-to-add/crown-mountain/IMG_1.HEIC").write_bytes(b"not really")
    (repo / "photos-to-add/crown-mountain/broken.jpg").write_bytes(b"not a jpeg")
    rep = gallery.run(repo)
    assert rep.added == [] and len(rep.problems) == 3
    assert not list((repo / "images/galleries/crown-mountain").glob("*-2.webp"))
    assert (repo / "photos-to-add/crown-mountain/broken.jpg").exists()   # left where it was
