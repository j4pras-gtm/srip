# asset content

The entries. Supplied by the owner, consumed by `chassis/sources.py`.

```
sources.json          declares the provider for every slot
deals.json            deal card records (array)
deals/<slug>.json     deal detail record, one file per slug
offers.json           offer card records — PARKED, empty until supplied
offers/<slug>.json    offer detail records — PARKED
_raw/                 cached raw responses when a slot uses an api provider
```

## Card record

`slug, provider, name, value, valueLabel, category, categoryKey, duration,
description, tags[], status, verified, featured, sourceUrl, logo, brand`

## Detail record

`slug, provider, name, value, valueLabel, category, categoryKey, duration,
description, eligibility, tags[], status, verified, sections[], faq[],
communityCta, communityLink`

Cards and details are joined on `slug`. A card with no detail record (or a
detail record with no card) is skipped and logged at build time.

## Switching a slot to an API

```json
{ "type": "api",
  "url": "https://api.example.com/v1/deals",
  "headers": { "Authorization": "Bearer ${DEALS_API_TOKEN}" } }
```

Then `export DEALS_API_TOKEN=…` and run `python chassis/build.py`. Nothing in
`chassis/` or `dist/` needs to change.

Because the deliverable is a static site, API inputs are fetched at build time
and baked into `dist/`; the shipped site makes no runtime calls.
