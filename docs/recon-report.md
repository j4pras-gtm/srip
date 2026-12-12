# StartupCredits rebuild — Recon report & implementation blueprint

Status: **Phase 0 + Phase 1 complete (bounded pass)**. Phase 2 blueprint below.
Last updated: 2026-12-12

## 0. Target resolution

The task brief shipped with every URL placeholder blank ("the site at:", "the repo:",
"the spreadsheet:"). Resolved by public search + structural match:

- **Reference site:** `https://www.startupcredits.dev/` — assumed target.
  - Evidence: brief title says "StartupCredits"; brief requires product landing pages at
    `domain.com/products/{offername}` and this site exposes exactly `/products/{slug}`
    plus a `/credits/{slug}` directory, `/categories`, `/about`, `/contact`, `/guides`,
    `/best`, `/vs`. No other candidate exposes `/products/{slug}`.
  - **Needs owner confirmation** (one line). Correct here if wrong.

## 1. Capability matrix (Phase 0)

| Resource | Status | Method | Notes |
|---|---|---|---|
| Firecrawl | ✅ working | `POST /v2/scrape`, key in env | v1 removed; `/v2/crawl` available. Screenshot flag unverified (`screenshot:true` → BAD_REQUEST). |
| Browser (viewport screenshots) | ✅ working | browser tool, fresh profile | User's real Chrome profile is locked (chrome.exe running) — public pages fine, no logins available. |
| GitHub read | ✅ | public API / `web_extract` | `j4pras-gtm` = 23 public repos. |
| GitHub write/push | ❌ | — | No `gh` CLI, no SSH keys, no credential helper, no token in env. |
| `srip` repo | ⚠️ empty | cloned to `C:\Users\Nithin\srip` | 0 commits. Cannot be a data source as-is. |
| Google Sheets | ❌ | — | No `gws` CLI; no sheet URL supplied; known OAuth revocation on the GL sheet. |
| Cloudflare | ❌ | — | No `wrangler`, no account/token/zone/domain supplied. |

## 2. Reference architecture

Static site, no framework, no build step:

```
index.html  credits.html  credits/{slug}.html  products.html
products/{slug}.html  categories.html  about.html  contact.html
guides/…  best/…  vs/…
assets/css/styles.css      (107 KB, full design system)
assets/js/app.js           (nav, scroll, reveals, modal, FAQ, search)
assets/js/products.js      (category filter + Buy-now modal)
assets/data/credits.js     (window.CREDITS_DATA — 9 programs)
assets/data/products.js    (window.PRODUCTS_DATA — 20 products)
assets/img/…               (logos via cdn.simpleicons.org)
```

Header nav: Home · Credits · Products · Categories · About · Contact · **[Buy credits]**.
Data is already separated from markup — the rebuild keeps that separation and upgrades it
to a documented JSON/CSV data layer.

## 3. Route map (verified from page link inventories)

| Route | Template | Notes |
|---|---|---|
| `/` | home | hero, logo wall, 3 trust cards, categories, top credits, reviews, FAQ, CTA, footer |
| `/credits` | directory listing | 9 cards + category filter (`?category=cloud\|ai\|devtools`) + methodology + FAQ |
| `/credits/{slug}` | program detail | 6 numbered sections (Overview, What's included, Eligibility, How to apply, Pro tips, FAQ) + related |
| `/products` | marketplace listing | 20 cards, filter All/Cloud/AI/Dev Tools/Bundles, "How it works" 3 steps |
| `/products/{slug}` | product detail | spec table, price, stock, What you get, Includes, Buyer requirements, How it works, FAQ, related |
| `/categories` | 3 category cards | links to `/credits?category=…` |
| `/about`, `/contact` | static | contact form |
| `/guides/{slug}`, `/best/{slug}`, `/vs/{slug}` | editorial | SEO content |

**Required new route:** `/products/{offername}` — copy the reference's product route.

## 4. Content schema (from `assets/data/products.js`, verbatim field list)

```
slug, name, provider, logo, brand, category(cloud|ai|devtools|bundle),
faceValue, faceValueUSD, priceUSD, savingsPct, stock, deliveryDays,
validity, accountType, summary, bullets[], includes[], requirements[]
```

Plus page-level (in the HTML, not the JS): `faq[]`, `howItWorks[]`, `related[]`.

Credits schema (`credits.js`): `slug, name, provider, handle, logo, brand, creditValue,
validity, stage, region, category[], description, sections[], faq[]`.

> Provenance note: the reference file itself states pricing is
> "reseller-market typical (~10–25% of face value) — placeholder". Its prices are
> marketing claims, not owner data. **Do not carry them into the new site as fact.**

## 5. Design tokens (extracted from `styles.css`)

```
--color-bg #ffffff   --color-surface #f7f7f5  --color-border #e5e5e0
--color-border-strong #111111  --color-text #111111  --color-text-muted #555555
--color-text-subtle #777777    --color-accent #ff5722  --color-accent-hover #e64a19
--color-success #1f7a3a        --color-warning #b25c00  --color-link #0a58ca
--font-sans "Inter"   --font-display "Plus Jakarta Sans"   --font-mono "JetBrains Mono"
--radius-2/4/8/16/24/32  --radius-pill 9999px
--container 1200px
--space-1..9 = 4/8/12/16/24/32/48/64/96px
--home-section clamp(64px, 9vw, 120px)
--display-1 clamp(2.5rem, 6vw, 4.75rem)
--cat-brand #111
```

Theme is light-only (no dark tokens found). Accent is orange `#ff5722`; near-black text;
off-white surface. Cards use 1px `#e5e5e0` borders and 16px radii.

## 6. Interactions to reproduce

- Mobile nav toggle (`aria-expanded`, slide-down).
- Sticky header; scroll reveal animations.
- Category filter on `/credits` and `/products` (client-side, `?category=` deep-link).
- FAQ accordion.
- Buy-now modal (product → pre-filled product + price, form validation, success state).
- Contact form (validation + success/error).
- Search (directory filter) — verify presence on `/credits`.

## 7. Assets

Logos are `https://cdn.simpleicons.org/{slug}/{color}` (Simple Icons CDN, CC0/Public Domain
source). No proprietary images detected. Everything else is CSS.

## 8. Blockers / inputs required

1. **Reference URL confirmation** (assume startupcredits.dev).
2. **Offer data source.** `srip` is empty. Owner sheet URL not supplied; no Sheets access.
   → Until supplied, offers are imported from the reference's public `/products` data and
   marked `status: placeholder` / `owner_required`. No fabricated prices.
3. **GitHub push credentials** (token or SSH) to publish source.
4. **Cloudflare** account id, API token, and target domain for deployment.

## 9. Placeholder policy

Imported reference rows carry `status: "imported_reference"` and
`provenance.source: "https://www.startupcredits.dev/products/{slug}"`. Any field the owner
has not confirmed is `owner_required`. Nothing is presented as final.
