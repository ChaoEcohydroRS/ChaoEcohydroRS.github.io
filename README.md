# Chao Wang: personal academic website

Source for `https://chaoecohydrors.github.io/`. Built with [Astro](https://astro.build), TypeScript, and
[Three.js](https://threejs.org), starting from the MIT-licensed
[Astro Scholar](https://github.com/shravanngoswamii/astro-scholar) template.

The homepage leads with three research themes: GeoAI and multi-sensor fusion, coastal processes, and
precision forestry. Each theme tile links to its part of the Research page.

The Research page opens with "From Canopy to Coast", a schematic 3D terrain model of eastern North
Carolina with one switch between **Observations** and **Estimates**. It is generated procedurally in
`src/scripts/terrain/scene.ts`. Nothing in it is measured data.

## Local preview

Requires Node 22 or newer.

```sh
npm install
npm run dev        # http://localhost:4321 with live reload
npm run build      # production build in dist/
npm run preview    # serve the production build
```

## Where to edit

| What | File |
|---|---|
| Name, role, opening sentence, navigation, email, profile links | `src/consts.ts` |
| The two project pages | `src/content/projects/*.md` (front matter holds contribution, baseline, test, uncertainties, links) |
| Short biography (homepage "About") | `src/content/pages/about.md` |
| Research themes: names, one-sentence descriptions, and the "Next" plan under each theme on the Research page | `src/data/themes.json`. Every card and project names its theme in a `theme` field (`geoai`, `coastal`, or `forestry`). |
| Teaching and mentoring page | `src/content/pages/teaching.md` |
| Animations on the Teaching page, their still frames and scripts | `public/teaching/` |
| Publications | `src/data/publications.bib` (`selected = {home}` shows an entry on the homepage, `theme = {<theme id>}` labels it there, and `project = {<project file name>}` lists it on that project page) |
| Talks page: conference presentations | `src/data/talks.json` (invited talks come from `cv.json`) |
| CV page: appointments, education, funding, datasets, talks, service | `src/data/cv.json` |
| Cards on the Research page without a page of their own ("group" is `ongoing` or `published`, "theme" places the card under a theme) | `src/data/research-lines.json` |
| Pictures on the homepage theme tiles | `src/pages/index.astro`. The GeoAI tile shows `public/research/coastal-wetland-layers.webp`, made by `tools/geoai_layers.py` from NISAR GCOV, Sentinel-1, Sentinel-2 and USGS lidar elevation of the lower Roanoke River. The other two tiles reuse the Pamlico Sound animation and the lidar video, and move only while the pointer is on them. |
| Pictures on the Research page cards | `public/research/<card id>.webp`, 1200 x 750. Alt text and credit are in `research-lines.json`, or in the `image` front matter of a project. `tools/research_images.py` makes the still pictures from public satellite and aerial imagery. To use your own photo or figure, replace the file and edit the alt text and credit. |
| Animations on the Research page cards | A card with `"animated": true` in its `image` shows an animated WebP, and `<card id>_still.webp` to visitors who ask for reduced motion. `tools/florence_animation.py` makes the Hurricane Florence one from the published flood maps. `tools/noreaster_animation.py` makes the Pamlico Sound one from NOAA's STOFS-2D-Global forecasts and ERA5 wind. Each script lists its data sources at the top. |
| Video on a Research page card | A card with `video: true` in its `image` plays `<card id>.mp4` while it is on screen, and shows `<card id>.webp` before that and to visitors who ask for reduced motion. `tools/lidar_flyover.py` makes the forest one from public USGS lidar points. |
| Colors, fonts, layout | `src/styles/global.css` |
| The 3D figure | `src/scripts/terrain/scene.ts`, `src/components/TerrainFigure.astro` |

To add a figure to a project page, put the image next to the Markdown file and add to its front matter:

```yaml
figure:
  src: ./my-figure.png
  alt: What the figure shows.
  caption: One-sentence caption.
```

To add the downloadable CV, save the PDF as `public/files/Chao-Wang-CV.pdf`. The "CV (PDF)" button on the
homepage and the download button on the CV page appear automatically once the file exists.

To add a portrait, save a square photo as `public/images/portrait.jpg`. It appears in the About section.

## The schematic figure

- The Research page first shows a still image of the Observations view. The switch swaps between two
  stills with CSS only, so it works without JavaScript and without WebGL.
- "View in 3D" loads Three.js and the scene on demand. Drag to rotate, or focus the model and use the
  arrow keys; Home or "Reset view" restores the camera. The switch never moves the camera.
- Reduced-motion settings turn off the cross-fade and the overlay animation.

The stills in `public/figure/` are rendered from the same scene. After editing `scene.ts`, regenerate them
(needs Google Chrome installed locally):

```sh
npm run stills
```

Blender was not available when the site was built, so the geometry is procedural and there is no GLB file.

## Checks

```sh
npm run check                 # TypeScript and Astro diagnostics
npm run build && npm run check:site      # every internal link, asset and anchor in dist/
npm run check:links           # external links and DOIs
npm run screenshots           # desktop and phone layouts, figure switch, 3D, fallbacks (needs Chrome)
```

To test the site as it would run under a repository subpath:

```sh
BASE_PATH=/some-repo npm run build
BASE_PATH=/some-repo npm run check:site
BASE_PATH=/some-repo npm run screenshots
```

Run a plain `npm run build` afterwards so `dist/` is the root build again.

## Deployment

`.github/workflows/deploy.yml` builds the site, runs the internal link check, and publishes with GitHub's
Pages actions on every push to `main`. It can also be started by hand:

```sh
gh workflow run deploy.yml
```

Repository settings this relies on: Settings > Pages > Source is "GitHub Actions", and Actions are enabled.

To check the published site in a browser run:

```sh
SITE_URL=https://chaoecohydrors.github.io/ npm run screenshots
```

## To do

Nothing on the site links to these yet, so there are no broken links.

- **CV as PDF**, saved to `public/files/Chao-Wang-CV.pdf`.
- **One figure for each project page.** Figures from the 2026 *Landscape Ecology* paper are published
  under CC BY-NC-ND, so they can be reused unmodified with attribution.
- **A portrait photo**, saved to `public/images/portrait.jpg`.
- **Results for the two current projects** when they can be made public. Both pages are marked "In
  progress" and state no results.
- **Press coverage and extra profile links** (ORCID, LinkedIn), if you want them listed.

## License

Code derived from the Astro Scholar template is under the MIT license in `LICENSE`. The text, the
publication data, and the schematic figure are © Chao Wang.
