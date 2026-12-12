# Data loading & provenance

## Source

Public reference site `https://www.startupcredits.dev/`, read-only, no auth,
no protection circumvention. Crawled with **Firecrawl v2** (`POST /v2/scrape`,
formats `markdown` + `links`). v1 endpoints are removed.

## URL set

Derived from the reference's own listing pages (`/products`, `/credits`) rather
than a full-site crawl. **43 pages captured** — see `docs/coverage.md`:

- 20 × `/products/{slug}`, 9 × `/credits/{slug}` (the offer/program content model)
- 5 listing/static: `/`, `/products`, `/credits`, `/categories`, `/about`
- 7 editorial: 3 `/guides/*`, 3 `/best/*`, 2 `/vs/*`
- 1 `/contact`

Three internal links are dead on the reference itself (404):
`/credits/amazon-web-services`, `/credits/startupcredits-bundle`, `/credits/vercel`.

`python scripts/load_data.py --list` prints the exact set.

## Pipeline

1. `load_data.py --crawl` → `POST /v2/scrape` per URL, 2s spacing, 429 backoff
   (6s × attempt, up to 8 attempts). Raw markdown, link inventory and the full
   JSON response are written to `data/raw/firecrawl/` untouched.
2. `load_data.py` (normalize) parses the raw markdown into
   `data/imported/products.json` and `credits.json`.
3. `data/imported/provenance.json` records the UTC timestamp, tool, source host,
   URL set and row counts.

Re-run any time; `--crawl` skips URLs already cached, so a refresh only costs
new pages.

## Schema

Products: `slug, name, provider, logo, category, faceValue, faceValueUSD,
priceUSD, savingsPct, stock, stockLabel, deliveryDays, validity, accountType,
sku, summary, bullets[], includes[], requirements[], howItWorks[], faq[],
related[], status, provenance`.

Credits: `slug, name, provider, logo, creditValue, validity, stage, region,
category, description, sections[{num,title,body}], faq[], applyUrl, related[],
status, provenance`.

## Conflicts and caveats

- The reference's own `assets/data/products.js` labels its prices
  "reseller-market typical (~10–25% of face value) — placeholder". Imported
  `priceUSD` values are therefore **marketing claims, not verified prices**.
- `github-for-startups` face value is `$30,000+`; `faceValueUSD` is stored as
  `30000` and the raw string is preserved in `faceValue`.
- Reference content is English; `–` dashes and `·` separators are preserved
  from the source.
- No Google Sheet data is incorporated: no sheet URL was supplied and no
  Workspace credentials are available in this environment.
