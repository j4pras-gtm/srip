# Coverage audit

Generated from the link inventories of every captured page plus the home page's
own link list. Method: normalize each internal URL to a slug, compare against the
set of captured raw markdown files in `data/raw/firecrawl/`.

## Result

- **43 pages captured** (raw markdown + link inventory in `data/raw/firecrawl/`)
- **0 real pages missing**
- 3 internal links are **404 on the reference itself** (not captured, correctly):
  - `/credits/amazon-web-services`
  - `/credits/startupcredits-bundle`
  - `/credits/vercel`
- `?category={cloud,ai,devtools}` are client-side filter states of `/credits`,
  not separate pages.
- 3 `mailto:` addresses, not pages: hello@, partners@, sales@startupcredits.dev

## Captured page list

Offer pages (20): /products/{aws-activate-1k, aws-activate-5k, aws-activate-25k,
aws-activate-100k, google-cloud-2k, google-cloud-25k, google-cloud-200k,
digitalocean-hatch-25k, digitalocean-hatch-100k, vultr-startup-5k,
vultr-startup-25k, render-startup-50k, github-for-startups, github-copilot-10k,
openai-startup-2500, openai-startup-25k, vercel-ai-gateway-5k,
bundle-cloud-starter, bundle-ai-stack, bundle-full-stack}

Program pages (9): /credits/{google-cloud, digitalocean, aws, render, vultr,
github-copilot, openai, vercel-ai-gateway, github}

Listing / static (5): /, /products, /credits, /categories, /about

Editorial (7): /guides/{what-are-startup-credits, how-to-get-aws-credits,
stacking-startup-credits}, /best/{startup-credits, ai-credits, cloud-credits},
/vs/{aws-vs-google-cloud, digitalocean-vs-aws}

Contact (1): /contact

## Not captured (deliberately)

- Reference log in / login-gated behaviour: none exists on the public site.
- `assets/css/styles.css`, `assets/js/app.js`, `assets/js/products.js`,
  `assets/data/products.js`, `assets/data/credits.js` were read directly from the
  origin (public static assets) for design tokens and schema cross-checks. They
  are reference material, not reused code.
