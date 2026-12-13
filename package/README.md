# siterip-site

A static Deals & Offers directory, packaged as four separable layers.

```
design/                     the theme source
  tokens.json               palette · type · spacing · radii · motion  ← edit this
  tokens.md                what each token group controls
  theme.css                 compiled from tokens.json (generated)

chassis/                    structure only — no copy, no entries
  layout.html               page shell (head, header slot, footer slot)
  components/               header · footer · card · breadcrumb · badges · faq
  containers/               home · catalog · categories · detail · page
  assets/                   site.css · detail.css · chrome.css · app.js · icons/ · img/
  sources.py                input adapter (file | api)
  build.py                  assembles everything into dist/

site content/               branded copy
  brand.json                name, domain, logo text, tagline, motto
  content.json              nav, hero, sections, FAQ, footer, catalog + detail copy
  pages/                    about.md · community.md

asset content/              the entries
  sources.json              declares the provider for every slot
  deals.json                deal card records
  deals/<slug>.json         deal detail records
  offers.json               offer card records — PARKED, empty
  offers/<slug>.json        offer detail records — PARKED

dist/                       the built static site — serve this folder
```

## Build

```bash
cd package
python chassis/build.py          # writes dist/
```

Serve `dist/` with any static host (or just open `dist/index.html`).

## Change the look

Edit `design/tokens.json`, re-run `build.py`. Palette, type, spacing, radii and
motion update on every page; no template, component or content file is touched.

## Change the words

Edit `site content/brand.json`, `site content/content.json` or
`site content/pages/*.md`, re-run `build.py`.

## Add an entry

Append a card record to `asset content/deals.json` and a matching detail file at
`asset content/deals/<slug>.json`, then re-run. Nothing else changes.

## Switch a slot to an API

`asset content/sources.json` declares each slot's provider:

```json
{ "cards":  { "deals": { "type": "file", "path": "deals.json" } },
  "detail": { "deals": { "type": "file", "path": "deals/{slug}.json" } } }
```

To fetch instead of read:

```json
{ "type": "api",
  "url": "https://api.example.com/v1/deals",
  "headers": { "Authorization": "Bearer ${DEALS_API_TOKEN}" } }
```

```bash
export DEALS_API_TOKEN=…
python chassis/build.py
```

`chassis/` and `dist/` need no changes. `${VAR}` resolves from the environment;
secrets are never written to the manifest, the `_raw/` cache, or the output.
Raw API responses are cached under `asset content/_raw/` for provenance.

Because the deliverable is static, API inputs are fetched **at build time** and
baked into `dist/`; the shipped site makes no runtime calls.

## Status policy

Imported entries carry a status: `verified` or `placeholder`. Placeholder
entries are visibly marked and nothing on them should be treated as final.
