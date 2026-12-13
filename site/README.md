# siterip — Deals & Offers directory

A curated directory of **Deals** (provider-issued credits, discounts, promotions)
and **Offers** (custom credit arrangements from the site owner). Both kinds share
one normalized JSON schema, one card system, and one landing-page layout.

Brand/domain: **siterip.dev**. No reference-site strings appear in the output.

## Run

```bash
cd site
python -m http.server 8077
# http://127.0.0.1:8077/
```

Any static file host works. Detail pages live in directories, so both
`/deals/<slug>` and `/deals/<slug>/` resolve.

## Build

```bash
python build.py
```

Reads `data/imported/credit-cards.json`, `data/programs/*.json`,
`data/offers/*.json`. Writes every HTML page plus `assets/data/deals.js` and
`assets/data/offers.js`.

`assets/css/site.css` is the reference design system and is **not** regenerated.
`assets/css/detail.css` (landing pages) and `assets/css/chrome.css` (anchor
overrides for the reference's button-based nav/footer) are static.

## Routes

| Route | Page |
|---|---|
| `/` | home |
| `/deals/` | deals catalog (search + category filter) |
| `/offers/` | offers catalog (search + category filter) |
| `/categories/` | category index |
| `/about/` | about |
| `/community/` | community + placeholder |
| `/deals/<slug>/` | deal landing page |
| `/offers/<slug>/` | offer landing page |

Aliases: `/credits/` → `/deals/`, `/products/` → `/offers/`,
`/products/<slug>/` → `/offers/<slug>/`, `/contact/` → `/community/`.

## Normalized schema

One record shape for both kinds:

```
kind, slug, provider, name, value, valueLabel, category, categoryKey, duration,
description, eligibility, tags[], featured, tone, verified, status, sourceUrl,
communityCta, communityLink, path
```

Long-form landing-page content (`sections[]`, `faq[]`) uses the same field names
on both kinds. Appending a record to `data/offers/*.json` or
`data/programs/*.json` and re-running `build.py` is the whole workflow.

## Community

The site-wide CTA is to join the community. General joins live in the header,
footer and `/community/`. Each entry's landing page carries the **entry-specific**
community CTA and shows the exact path that community messages should link back
to (`/deals/<slug>/`, `/offers/<slug>/`).

`COMMUNITY` in `build.py` is the placeholder
`https://chat.whatsapp.com/REPLACE_WITH_COMMUNITY_LINK`. Replace it there when
the live URL is supplied — no component change needed.

## Content decisions

- **Deals** are the 9 provider programs; status `verified`.
- **Offers** are the 20 imported custom offers; status `placeholder` — the source
  prices are the reference's own "reseller-market typical" placeholders and are
  not presented as final.
- **Neutral prose:** `neutralize()` in `build.py` rewrites founder-framed
  wording ("founders" → "teams") at build time. Raw imported JSON is untouched.
  Entry *names* are left exactly as supplied (e.g. "Full-Stack Founder Bundle").
- **Link correction:** the imported OpenAI link (`openai.com/forum/`) is 404;
  the site uses `openai.com/startups/`. See `DEAL_LINK_FIXES`.
- Homepage keeps hero, provider strip, featured deals, categories, metrics, FAQ.
  How-it-works, guides, reviews and the newsletter band are removed; visible
  section and category numbering is removed.
- Landing-page design is the one built earlier and retained; the reference's own
  detail template was not copied.

## Files

```
index.html  deals/  offers/  categories/  about/  community/
credits/  products/  contact/        # aliases (redirect pages)
assets/css/{site,detail,chrome}.css
assets/js/site.js
assets/data/{deals,offers}.js        # generated, normalized records
assets/icons/*.svg                   # Simple Icons (CC0), vendored, white
assets/img/logo.svg
```
