# siterip — local credits site

A local, partial recreation of a startup-credit directory page. Content is the
credits directory (9 programs); branding is **siterip.dev** and no reference-site
strings appear anywhere in the output.

## Run

```bash
cd site
python3 -m http.server 8077
# open http://127.0.0.1:8077/credits/
```

Any static file server works. `/` redirects to `/credits/`.

## Build

```bash
python3 build.py
```

Reads `data/imported/credit-cards.json` + `data/programs/*.json`, writes
`index.html`, `credits/index.html`, `credits/<slug>.html`, `assets/data/credits.js`.

`assets/css/styles.css`, `assets/js/app.js` and `assets/icons/*.svg` are static and
not regenerated.

## Pages

- `/credits/` — directory: hero, filterable card grid (9), methodology, FAQ, footer
- `/credits/<slug>.html` — program detail: spec list, 6 numbered sections, FAQ,
  apply CTA, related programs
- `/credits/?category=cloud|ai|devtools` — category filter (deep-linkable)

## Icons

Brand marks are Simple Icons (CC0 1.0), vendored as white SVGs in
`assets/icons/` so the site has no external icon dependency. Source:
`https://cdn.jsdelivr.net/npm/simple-icons@13/icons/<slug>.svg`.

## Fonts

Inter + Plus Jakarta Sans via Google Fonts. If fonts cannot load, the stack falls
back to system sans.

## Notes / deviations

- Nav and footer links point only to pages that exist in this partial build;
  the reference's `/products`, `/categories` and guide links are omitted.
- The hero secondary CTA reads "How we verify" (anchor) instead of the
  reference's "Explore categories".
- Category filtering is applied client-side from the `?category=` param; the
  reference has no visible filter control on this page either.
- Detail pages reproduce the reference's detail template: brand banner, white
  breadcrumb over it, overlapping logo tile, right-aligned amount, provider /
  title / summary / tags, apply + secondary CTAs, 5-fact strip, two-column body
  (sections + sticky apply card and table of contents), apply banner, related
  credits.
- **Link correction:** the imported reference data points OpenAI at
  `https://openai.com/forum/`, which returns 404. The site uses the official
  program page `https://openai.com/startups/` (verified HTTP 200). The imported
  dataset is left untouched; the substitution lives in `build.py` (`LINK_FIXES`).
- `https://www.vultr.com/startups/` returns 403 to a plain HTTP client (bot
  protection). The URL is the provider's official startups page; it renders in a
  browser.

## External links (all verified HTTP 200 unless noted)

| Program | Link |
|---|---|
| AWS Activate | https://aws.amazon.com/activate/ |
| Google for Startups Cloud | https://cloud.google.com/startup |
| DigitalOcean Hatch | https://www.digitalocean.com/hatch |
| Render for Startups | https://render.com/startups |
| Vultr Startup Program | https://www.vultr.com/startups/ (403 to bots) |
| GitHub for Startups | https://github.com/enterprise/startups |
| GitHub Copilot for Startups | https://github.com/enterprise/startups |
| OpenAI Startup Program | https://openai.com/startups/ (corrected) |
| Vercel AI Gateway Credits | https://vercel.com/startups |
