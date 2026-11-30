"""Add the photos dropped in photos-to-add/<gallery>/ to that gallery.

    .venv/Scripts/python.exe -m tools.gallery

For each photo: a web-sized WebP copy (1600 px on the long side, every bit of metadata,
GPS included, removed) goes to images/galleries/<gallery>/, and a <figure> for it is added
at the end of gallery-<gallery>.html. The original is then moved to photos-to-add/added/<gallery>/
so it isn't added twice. Nothing in photos-to-add/ is committed (see .gitignore).
"""
from __future__ import annotations

import html
import re
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, UnidentifiedImageError

from .topo.photo import make_web_copy

REPO = Path(__file__).resolve().parents[1]
INBOX = "photos-to-add"
EXTS = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff"}
MAX_PX, QUALITY = 1600, 90


@dataclass
class Report:
    added: list[str] = field(default_factory=list)       # "gallery: file → webp"
    problems: list[str] = field(default_factory=list)


def galleries(repo: Path) -> dict[str, Path]:
    """{slug: gallery page} for every gallery-<slug>.html."""
    return {p.stem.removeprefix("gallery-"): p for p in sorted(repo.glob("gallery-*.html"))}


def _gallery_name(page_text: str, slug: str) -> str:
    m = re.search(r"<h1>(.*?)</h1>", page_text, re.S)
    return html.unescape(m.group(1).strip()) if m else slug.replace("-", " ").title()


def _next_number(folder: Path, slug: str) -> int:
    nums = [int(m.group(1)) for p in folder.glob(f"{slug}-*.webp")
            if (m := re.fullmatch(rf"{re.escape(slug)}-(\d+)", p.stem))]
    return max(nums, default=0) + 1


def _figure(src: str, alt: str, w: int, h: int) -> str:
    return (f'            <figure>\n'
            f'                <img data-title="Photo title" src="{src}" alt="{html.escape(alt)}" '
            f'width="{w}" height="{h}" loading="lazy" decoding="async">\n'
            f'            </figure>\n')


def _insert(page_text: str, figure: str) -> str:
    """Add the figure as the last photo in the page's photo-collection."""
    start = page_text.index('<div class="photo-collection">')
    end = page_text.index("        </div>\n    </main>", start)   # the collection's closing tag
    return page_text[:end] + figure + page_text[end:]


def run(repo: Path = REPO) -> Report:
    rep = Report()
    inbox = repo / INBOX
    pages = galleries(repo)
    for slug in pages:                                   # a ready folder for every gallery
        (inbox / slug).mkdir(parents=True, exist_ok=True)

    for folder in sorted(p for p in inbox.iterdir() if p.is_dir() and p.name != "added"):
        photos = sorted((p for p in folder.iterdir() if p.is_file() and not p.name.startswith(".")),
                        key=lambda p: p.name.lower())
        if not photos:
            continue
        slug = folder.name
        if slug not in pages:
            rep.problems.append(f"{INBOX}/{slug}/: there's no gallery-{slug}.html page, so its photos were skipped "
                                f"(folders that work: {', '.join(pages)})")
            continue
        page = pages[slug]
        text = page.read_text(encoding="utf-8")
        name = _gallery_name(text, slug)
        out_dir = repo / "images" / "galleries" / slug
        for src in photos:
            if src.suffix.lower() not in EXTS:
                rep.problems.append(f"{INBOX}/{slug}/{src.name}: not a supported photo type "
                                    f"({', '.join(sorted(EXTS))}); export it as JPEG first")
                continue
            n = _next_number(out_dir, slug)
            dest = out_dir / f"{slug}-{n}.webp"
            try:
                w, h = make_web_copy(src, dest, max_px=MAX_PX, quality=QUALITY)
            except (OSError, UnidentifiedImageError, Image.DecompressionBombError) as e:
                dest.unlink(missing_ok=True)
                rep.problems.append(f"{INBOX}/{slug}/{src.name}: couldn't be read ({e})")
                continue
            rel = dest.relative_to(repo).as_posix()
            text = _insert(text, _figure(rel, f"A photo from {name}", w, h))
            page.write_text(text, encoding="utf-8", newline="")
            done = inbox / "added" / slug
            done.mkdir(parents=True, exist_ok=True)
            target = done / src.name
            k = 2
            while target.exists():                       # don't overwrite an earlier original
                target = done / f"{src.stem} ({k}){src.suffix}"
                k += 1
            shutil.move(str(src), target)
            rep.added.append(f"{slug}: {src.name} → {rel} ({w}×{h})")
    return rep


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    rep = run()
    for line in rep.added:
        print(f"✓ {line}")
    for line in rep.problems:
        print(f"  problem: {line}")
    if not rep.added and not rep.problems:
        print(f"Nothing to add. Put photos in {INBOX}/<gallery>/ (one folder per gallery) and run this again.")
    elif rep.added:
        print(f"\n{len(rep.added)} photo(s) added. Each has a placeholder title (data-title) and description (alt)"
              " in its gallery page; change those to your own.")
    return 1 if rep.problems else 0


if __name__ == "__main__":
    sys.exit(main())
