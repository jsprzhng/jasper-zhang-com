# jasper-zhang.com

Source for [jasper-zhang.com](https://jasper-zhang.com), the personal website and portfolio of Jasper Zhang.

## Overview

A small, fast, multi-page static site:

- **Home** (`index.html`): a full-screen hero with my name and title
- **Projects** (`projects.html`): cards with a short description and tags for each project
- **Photography** (`photography.html`): a photo gallery

A fixed menu bar sits at the top of every page, and the footer at the bottom carries the copyright, an "email" button that copies the address, and LinkedIn. "JZ" on the left links home, and the buttons on the right open each page.

## Tech

- Plain HTML and CSS, with no framework, build step, or dependencies
- One shared stylesheet (`styles.css`) and a small script (`main.js`) that keeps the footer year current and runs the copy-email button
- Responsive layout with a deep forest-green theme
- Typeset in [Source Serif 4](https://fonts.google.com/specimen/Source+Serif+4), loaded from Google Fonts

## Project structure

```
.
├── index.html        # Hero / home page
├── projects.html     # Projects
├── photography.html  # Photo gallery
├── styles.css        # Shared styles
├── main.js           # Footer year + copy-email button
└── images/
```

## Running locally

There's nothing to install. Open `index.html` in a browser, or serve the folder so it behaves like the live site:

```sh
# Python 3
python -m http.server 8000
# then visit http://localhost:8000
```

## Editing content

| To change… | Edit                                                                                  |
| ---------- | ------------------------------------------------------------------------------------- |
| Menu bar   | the `<header class="nav">` block, which is repeated at the top of each page            |
| Projects   | the `<article class="card">` entries in `projects.html`; copy one to add another       |
| Photos     | drop them in `photos-to-add/<gallery>/` and run `.venv/Scripts/python.exe -m tools.gallery` (see `photos-to-add/README.md`) |
| Contacts   | the `data-email` on the footer's email button and the LinkedIn link in the `<footer>` block, repeated at the bottom of each page |
| Colors     | the CSS variables in `:root` at the top of `styles.css`                               |

## Deployment

The site is fully static, so any static host can serve it as-is (GitHub Pages, Netlify, Cloudflare Pages, and so on). Point the host at the repo root and use `index.html` as the entry page.
