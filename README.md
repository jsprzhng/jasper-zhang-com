# jasper-zhang.com

Source for my personal website, [jasper-zhang.com](https://jasper-zhang.com). I'm a Mechanical Engineering student at the University of Waterloo.

## What's on the site

- **Home** (`index.html`): my name and title over a contour map of a hike I've done (see below).
- **Projects** (`projects.html`): one section per project (title, photo or slider, text).
- **Photography** (`photography.html`): a silent looping video banner (`video/`) above a grid of
  galleries. Each card opens a `gallery-<name>.html` page,
  where clicking a photo shows it enlarged with its title (`gallery.js`).

Every page has the same menu bar at the top and footer at the bottom (copyright year, a button that
copies my email address, and GitHub and LinkedIn links; `main.js`).

The site itself is plain HTML, CSS and JavaScript with no framework and no build step. The font,
Source Serif 4, is self-hosted in `fonts/` (license in `fonts/OFL.txt`). Two Python tools generate
some of the files the site serves: the topo maps in `topo/` and the gallery photos in `images/galleries/`.

## The topo hero

The background on the home page is a contour map of one of my hikes, picked at random.

1. **Hike config.** Each hike is a short YAML file in `hikes/`: a name, one location (`center`,
   `gpx` or `bbox`), and optionally a photo, a marker position and a gallery page.
   `hikes/_template.yaml` lists every option.
2. **Elevation data.** `python -m tools.topo build` works out the map area on a UTM grid and
   downloads 30 m elevation data: Copernicus GLO-30 by default, or NRCan MRDEM-30 for Canada.
   Downloads are cached in `.cache/dem/`.
3. **Contours to SVG.** The elevation grid is smoothed, traced into contour lines, simplified and
   written to `topo/<slug>.svg`, with every 5th line thicker and some labelled. Each SVG is kept
   under 100 KB and 400 paths; if it's over, the build loosens the simplification and then raises
   the contour interval. If the hike has a photo, a WebP copy with its metadata removed goes to
   `topo/<slug>.webp`. `topo/manifest.json` lists the hikes in rotation.
4. **On the page.** `hero-topo.js` reads the manifest, picks a random hike (not the one shown last
   time), and inlines its SVG. On the first visit in a browser session the lines draw in, lowest
   elevation first; later visits fade in, and reduced-motion settings show it still. A tag in the
   corner shows the hike's name, coordinates and the elevation where the photo was taken (or the
   map's elevation range if there's no photo), with an "another hike" button when there are at
   least two hikes. A pulsing marker opens a card with the photo; its caption links to the hike's
   gallery if it has one. If the map can't load, the hero shows just the text.

More detail, including every config option and fixes for common problems, is in `tools/topo/README.md`.

## The gallery tool

Put photos in `photos-to-add/<gallery>/` and run `python -m tools.gallery`. For each photo it:

1. writes a WebP copy, 1600 px on the long side with all metadata (including GPS) removed, to
   `images/galleries/<gallery>/`
2. adds it as the last photo on `gallery-<gallery>.html`, with an empty title (`data-title`) and a
   generic description (`alt`) to fill in
3. moves the original to `photos-to-add/added/<gallery>/`

Nothing in `photos-to-add/` is committed except its README.

## Running locally

To view the site, serve the repo root:

```sh
python -m http.server 8000
# then open http://localhost:8000
```

The tools and tests run in a Python 3.12 virtual environment (Windows PowerShell commands, from
the repo root):

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r tools/topo/requirements-dev.txt
# browsers for the tests; the tests look for them in .cache/ms-playwright
$env:PLAYWRIGHT_BROWSERS_PATH = "$PWD\.cache\ms-playwright"
.venv\Scripts\python -m playwright install chromium firefox
```

## Running the tests

```powershell
.venv\Scripts\python -m pytest                    # everything
.venv\Scripts\python -m pytest tools/topo/tests   # just the topo build tool
```

- `tools/topo/tests/`: the hike config checks and the build pipeline.
- `tests/test_hero.py`: the home page hero in Chromium and Firefox, using two fixed sample hikes
  from `tests/fixtures/topo/` so the results don't depend on the real hikes.
- `tests/test_pages.py`: the Projects, Photography and gallery pages, the lightbox and the footer.
- `tests/test_gallery_tool.py`: the gallery tool.
- `tests/test_terrain.py`: checks each real map against elevation data downloaded separately
  (needs the internet the first time).

Screenshots go to `test-screenshots/`, which is not committed.

## Adding a hike

```powershell
.venv\Scripts\python -m tools.topo new joffre-lakes      # creates hikes/joffre-lakes.yaml
# edit it: set the name and one location, optionally a photo and a gallery
.venv\Scripts\python -m tools.topo build                 # builds changed hikes and the manifest
.venv\Scripts\python -m tools.topo preview joffre-lakes  # opens a preview in the browser
```

Then commit `hikes/` and `topo/`. In Claude Code, `/add-hike` does the same steps
(`.claude/commands/add-hike.md`). To take a hike out of the rotation, set `in_rotation: false` in its
YAML file and build again.

## Adding a gallery

1. Copy an existing gallery page to `gallery-<slug>.html`. Change the title, description meta tag
   and `<h1>`, the `photos-to-add/<slug>/` path in the comment, and delete the old `<figure>`.
2. In `photography.html`, copy one of the `<li>` cards and point it at the new page. The card title
   should match the page's `<h1>`.
3. Run `python -m tools.gallery` once to create `photos-to-add/<slug>/`, put the photos in it, and
   run it again.
4. Set the card's cover image in `photography.html` to one of the new photos (a 3:4 portrait, so
   none of it is cropped), and fill in each
   photo's `data-title` and `alt`.
5. To link a hike's photo card to the gallery, add `gallery: gallery-<slug>.html` to its YAML file
   and build again.

## Project structure

```
.
├── index.html                  # home page with the topo hero
├── projects.html               # Projects
├── photography.html            # grid of galleries
├── gallery-*.html              # one page per gallery (6)
├── styles.css                  # all styles
├── main.js                     # footer year and copy-email button
├── gallery.js                  # enlarged photo view on gallery pages
├── slider.js                   # photo/video slider on the Projects page
├── hero-topo.js                # picks, shows and animates the hero map
├── favicon.ico
├── apple-touch-icon.png
├── fonts/                      # Source Serif 4 (WOFF2) and its license
├── images/galleries/<slug>/    # web copies of gallery photos
├── images/projects/<project>/  # project photos and screenshots
├── video/                      # Photography banner (full-size and phone) and WATisEmpty demo, with still posters
├── topo/                       # built maps: <slug>.svg, <slug>.webp, manifest.json
├── hikes/
│   ├── _template.yaml          # every config option, commented
│   ├── <slug>.yaml             # one file per hike (5)
│   ├── photos/                 # original hike photos
│   └── gpx/                    # GPX tracks (empty for now)
├── photos-to-add/README.md     # inbox for the gallery tool
├── tools/
│   ├── gallery.py              # python -m tools.gallery
│   └── topo/                   # python -m tools.topo {new,build,preview,list}
│       ├── README.md
│       ├── requirements.txt
│       ├── requirements-dev.txt
│       ├── cli.py, config.py, area.py, dem.py, contours.py, svg.py,
│       │   build.py, manifest.py, photo.py, preview.py
│       └── tests/
├── tests/                      # browser, gallery tool and terrain tests
│   └── fixtures/topo/          # two fixed sample hikes for the hero tests
├── pytest.ini
├── .claude/commands/add-hike.md   # the /add-hike command
└── topo-background-prompt.md   # the prompt the topo system was built from
```
