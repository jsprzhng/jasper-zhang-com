# jasper-zhang.com

Source for [jasper-zhang.com](https://jasper-zhang.com), the personal website and portfolio of Jasper Zhang.

## Overview

A small, fast, single-page site that introduces who I am and collects my work in one place. It has:

- **Intro**: a short bio with links to GitHub, LinkedIn, and my résumé
- **Projects**: cards with a short description and tech tags for each project
- **Experience**: a timeline of roles and education
- **Skills**: the languages, frameworks, and tools I work with
- **Contact**: how to reach me

## Tech

- Plain HTML and CSS in a single `index.html`, with no framework, build step, or dependencies
- Responsive layout that works from phone width up
- Automatic light and dark themes via `prefers-color-scheme`
- A one-line script that keeps the footer year current

## Project structure

```
.
├── index.html   # The entire site: markup, styles, and the footer-year script
└── README.md
```

## Running locally

There's nothing to install. Open `index.html` in a browser, or serve the folder so it behaves like the live site:

```sh
# Python 3
python -m http.server 8000
# then visit http://localhost:8000
```

## Editing content

All content is in `index.html`:

| To change…    | Edit                                                                                    |
| ------------- | --------------------------------------------------------------------------------------- |
| Bio and links | the `.hero` section (update the GitHub/LinkedIn URLs to your profiles)                  |
| Projects      | the `<article class="project">` cards in `#projects`; copy one to add another           |
| Experience    | the `<li>` entries in `.timeline`                                                       |
| Skills        | the paragraph in `#skills`                                                              |
| Colors        | the CSS variables in `:root` (light) and the `prefers-color-scheme: dark` block (dark)  |

The résumé button links to `resume.pdf`. Add that file to the repo root so the link works.

## Deployment

The site is fully static, so any static host can serve it as-is (GitHub Pages, Netlify, Cloudflare Pages, and so on). Point the host at the repo root and use `index.html` as the entry page.
