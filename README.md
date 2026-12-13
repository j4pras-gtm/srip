# srip — StartupCredits rebuild

Destination repo for the rebuilt StartupCredits site: structured offer data,
the static site source, and the audit trail.

## Layout

```
data/
  raw/firecrawl/        raw Firecrawl v2 responses (markdown + link inventory) — provenance
  offers/               ONE JSON PER OFFER PAGE: <slug>.json (+ index.json)
  programs/             one JSON per program page: <slug>.json
  imported/
    products.json       all 20 offers combined (index/denormalized view)
    credits.json        all 9 programs combined
    provenance.json     source URLs, crawl timestamp, counts, status policy
scripts/
  load_data.py          Firecrawl crawl + normalize (reproducible refresh)
docs/
  recon-report.md       Phase 0/1 reconnaissance + blueprint
  data-loading.md       how the data is sourced and refreshed
site/                   the Deals & Offers static site — see site/README.md
```

## Site

`siterip.dev` — a neutral directory of **Deals** (provider credits/discounts/
promotions) and **Offers** (owner-supplied custom credit offers), sharing one
normalized schema, card system and landing-page layout.

```bash
cd site
python build.py                 # regenerate every page from data/
python -m http.server 8077      # serve
```

Routes: `/`, `/deals/`, `/offers/`, `/categories/`, `/about/`, `/community/`,
`/deals/<slug>/`, `/offers/<slug>/`; aliases `/credits/`, `/products/`,
`/products/<slug>/`, `/contact/`. Full architecture in `site/README.md`.

## Data loading

```bash
export FIRECRAWL_API_KEY=...        # never commit this
python scripts/load_data.py --crawl   # crawl reference pages, then normalize
python scripts/load_data.py           # re-normalize from cached raw
```

Source: `https://www.startupcredits.dev/` (public pages only, read-only).

## Status policy

Every imported row carries `status: "imported_reference"` and a
`provenance.source` URL. Nothing is owner-confirmed. Fields the owner has not
supplied are `owner_required`; nothing is fabricated.

## Deployment

Static output → Cloudflare Pages. Build/command and domain are recorded in
`docs/recon-report.md` §8 until the owner supplies Cloudflare account details.
