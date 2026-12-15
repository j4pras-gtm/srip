# Siterip v2 — compact Cloud Credits design

A second version of the Siterip directory, rebuilt to the `designmd.txt` brief:
Jura display type + Inconsolata utility text, aqua `#2BDFDC` action colour,
thin `#E5E7EB` borders, 16px card radius, dense catalog tables, and a reduced
vertical rhythm.

Same data as v1. Different chassis, design system and page structure.

## Layers

| Layer | Owns | Never contains |
|---|---|---|
| `design/` | `tokens.json` (palette, type scale, spacing, radii, layout, motion) | layout, copy, entries |
| `chassis/` | `layout.html`, `components/`, `containers/`, `assets/`, `app.js`, `build.py` | hardcoded copy, hardcoded entries |
| `site content/` | `brand.json`, `content.json` — every visitor-facing string | entry data |
| `asset content/` | `sources.json`, `deals.json` + `deals/<slug>.json`, `offers.json` | page copy |
| `dist/` | build output, servable | source of truth |

`python chassis/build.py` regenerates `dist/` from the four layers.

## What changed from v1

- **Type**: Jura (display) + Inconsolata (body/nav/labels/tables), replacing
  Space Grotesk + DM Sans. Header type is deliberately large (logo 33px, nav 24px).
- **Colour**: aqua `#2BDFDC` primary, `#0EA5A4` strong, slate `#374151` secondary,
  pale aqua `#EDFDFC` soft surfaces, `#040404` on-surface.
- **Nav**: Home, Deals, Offers, Playbooks, Join community. About and Community
  live in the footer only.
- **Home**: hero → pale-aqua provider band → top-ten deal cards (5-up, then 4/3/2)
  → playbooks table (first six) → bordered metrics strip → FAQ → dark community CTA.
- **Catalog**: `/deals` and `/offers` are tables (Deal / Value / Duration /
  Category / View), with search, category filters, result count and a
  "Normalized JSON" status. Horizontal scroll below the table's min width.
- **Detail**: About → Deal specs → Rules → Details (+ "What you get" + Redeem
  block with the official source URL) → Next steps (community). No numeric labels.
- **Playbooks**: `/playbooks` is a table catalog (Playbook / Type / Tags /
  Source / View) with search and type filters, plus a detail page per playbook
  carrying the imported content (install command, source repository, and the
  normalized sections — paragraphs, lists, code, tables).

## Theme

Edit `design/tokens.json` and rebuild. `chassis/build.py` compiles it to
`dist/assets/theme.css`; no component, container or content file changes.

## Staged blocks and approval

`asset content/staging/<slug>.json` is a pending block; `<slug>.state.json` carries its
review state. Nothing there touches production.

```bash
# 1. processor: source -> canonical JSON
node pipeline/deal-processor.mjs --input <url-or-list> \
  --llm-lib pipeline/lib/llm-openai-compat.mjs --model <id> \
  --format canonical --out pipeline/out/deal.json

# 2. stage it (never publishes)
node pipeline/import-canonical.mjs --in pipeline/out/deal.json \
  --stage --batch batch-2026-12-14-1

# 3. render the approval view (approved + pending, writes dist-staging/)
python3 chassis/build.py --staging
```

Open `/deals/<slug>/` on the staged deployment: the block renders with an approval bar
(Accept / Reject / Rewrite) and its batch and iteration. Production is built with
`python3 chassis/build.py` (no `--staging`) and does not contain pending blocks.

State machine: `pending → approved → promoted`, or `pending → rewrite (comment)` which
feeds the rewrite queue and returns as the next iteration, or `pending → rejected`.
`state` also goes `stale` when the approved content hash no longer matches.

Branches: `main` = production (approved only), `staging` = main + pending blocks.
A block is promoted by copying its record into `asset content/deals/` on `main`.

**Never commit `asset content/staging/` on `main`.** Stage data lives on `staging`
only. When committing on main, add paths explicitly rather than `git add -A`:

```bash
git add -A -- . ':!asset content/staging'
```

## Deal pipeline

`pipeline/` turns any deal source into canonical JSON and lands it in the data
layer:

```
source (URL / MD / HTML / JSON / CSV)
  → pipeline/deal-processor.mjs     discover → fetch official page → normalize
  → canonical-deal.schema.json      validation contract
  → pipeline/import-canonical.mjs   publish or queue for human review
  → asset content/deals/<slug>.json
```

See `pipeline/README.md` for commands, options and the review rules. Short
version: `node pipeline/deal-processor.mjs --input <url> --dry-run` parses and
fetches with plain Node; the LLM steps need the Manus runtime
(`--llm-lib`, or `SITERIP_LLM_LIB`). Nothing is published until the importer
sees `humanReviewRequired: false` and status `verified` — everything else is
queued under `asset content/review/`.

## Playbook data

`asset content/playbooks.json` is the catalog index; `asset content/playbooks/<slug>.json`
is the full record used on the detail page. 18 playbooks were imported from a public
open-source GTM hub and normalized into this data layer.

Debranding: the site presents these as Siterip playbooks — no source brand in any
displayed prose (verified zero brand mentions in names, descriptions, intros, or
sections). Install commands and repository URLs are left verbatim on purpose:
they are functional, and changing them would break the clone commands. The detail
page shows the repository and the imported page as provenance.

Append a record to both files to add a playbook — no template or route change.

## Review desk

The staged site is static, so a click there cannot persist a decision. The desk
is the write side: it lists pending blocks by batch, records Accept / Reject /
Rewrite (+ comment), and promotes approved blocks to production.

```bash
node pipeline/review-desk.mjs --port 8083     # http://127.0.0.1:8083
```

- **Accept** → block state `approved` on the `staging` branch.
- **Reject** → block state `rejected`; nothing is copied to production.
- **Rewrite + comment** → state `rewrite`, and the comment is appended to
  `v2/rewrite-queue/<bucket>/<slug>.json` as the enrichment instruction for the
  next iteration of that block.
- **Promote approved to production** → copies each approved record into
  `asset content/<deals|offers|playbooks>/<slug>.json`, updates the bucket index,
  commits and pushes `main`, then marks the block `promoted` on `staging`.

Decisions are written with a throwaway git index (`GIT_INDEX_FILE`), so the
checkout never changes branch and the working tree is untouched. Local only —
do not expose the port.

## Intake

Register a source plus a human instruction, and classify whether the work is
one-time or recurring:

```bash
node pipeline/intake.mjs --source <url-or-file> --note "<how to process it>"
node pipeline/intake.mjs --list
```

Writes `v2/config/intake.json` (`mode`, `cadence`, normalized `instruction`,
confidence, and the reason). The classifier derives the cadence from your note;
edit it by hand when it gets it wrong. Nothing in the store executes yet — it is
the schedule an operator or cron consumes.

## Dedupe

Drop duplicates **before** anything is fetched or normalized:

```bash
node pipeline/dedupe.mjs --seed                       # rebuild the ledger from live content
node pipeline/dedupe.mjs --in candidates.json         # report
node pipeline/dedupe.mjs --in candidates.json --update   # print new only + extend the ledger
```

Every entry gets a tag signature — provider tokens, name tokens, category/type,
explicit tags, and the link domain. An incoming entry is dropped when it shares a
hard key (normalised URL, or `provider + name` slug) with something already seen,
or when its tag signature overlaps ≥75% with an entry from the same provider. The
tag rule is what catches the same program reached through a different aggregator
URL. Duplicates within one batch collapse too, and `--seed` makes sure nothing
already live is ever re-offered. The ledger is `v2/state/seen.json`.

### "Same url" means the vendor's own page, never a listing

A URL is only trusted as identity when it is **not on a host the batch was
discovered from**. Pass `--origin <url>` (repeatable), or include a top-level
`source`/`sources` in the input, and any candidate pointing back at those hosts is
marked `selfRef` and skipped by the URL rule — identity falls back to slug/tags.
Without this, an aggregator that stamps its own URL onto every entry collapses a
whole batch into one "duplicate": five different programs came back as
`1 new · 4 duplicate(s)`, all matched `same url -> mixpanel-for-startups`.
See `fixtures/dedupe-selfref-cases.json`.

## Source class: vendor page or third-party listing?

The processor assesses every record it produces (`provenance.thirdParty`) so the
reviewer sees the judgement instead of making it:

```bash
node pipeline/source-class.mjs          # show learned classes
```

Two signals, cheapest first:

1. **Learned** — a reviewer's rejection/rewrite note naming a third-party site
   records that host in `v2/state/source-classes.json`, evidence kept verbatim.
   Learned classes win over inference on every later run.
2. **Inferred** — the brand appearing in the domain means the vendor's own page;
   otherwise a very high count of unrelated outbound domains (≥40) means a
   directory. The processor already holds those links, so this costs nothing.

Verified live: `mixpanel.com/startups/` → first_party ("provider name appears in
mixpanel.com"); `github.com/dakshshah96/awesome-startup-credits` → third_party,
strong ("53 unrelated outbound domains"). Big vendor pages link out to
legal/social/CDN too, which is why the directory bar is high.

Nothing is dropped on this basis — it is a note for the human gate, and the human
gate then teaches the classifier.

### One interpreter for everything a reviewer types

`pipeline/note-intent.mjs` is the single function behind both the rewrite
instruction and the third-party marking, so a comment cannot mean two different
things in two places:

| you type | rewrite instruction | third-party |
|---|---|---|
| "mirror the vendor layout" | yes | — |
| "this page is a directory of deals, not the provider" | — | **learned** |
| "aggregator listing — also tighten the headline" | yes | ambiguous, needs confirmation |

A note that both claims a third-party source *and* asks for edits is surfaced as
ambiguous rather than silently recorded — a stray word in an edit request must
not poison the source ledger.

## Anomaly flags

Advisory notes a reviewer sees at staging — nothing is dropped or changed:

```bash
node pipeline/anomalies.mjs          # scan live content + staged blocks -> state/anomalies.json
```

- `duplicate_url` — one page URL on more than one entry. Two different entries
  sharing a URL are more likely two real deals than one duplication, so this
  asks for a look rather than deleting anything.
- `shared_domain` — several distinct **deals/offers** pointing at one domain.
  Playbooks are excluded: a publisher's hub legitimately hosts many repos.
- `third_party` — ingested from a third-party listing rather than the vendor's
  own page (`intake.mjs --third-party`).

Flags render on the staged detail page (a "Review notes" strip) and in the
review desk. Regenerate after staging a batch; production currently reports zero.

## Data

`asset content/deals.json` is the card/table index; `asset content/deals/<slug>.json`
is the full record used on the detail page (sections, eligibility, FAQ, source URL).
Append a record to both to add a deal — no template or route change.

Records carry a `status` (`verified` / `placeholder`). Placeholders render a
"Placeholder" marker and are never presented as final. Missing facts render as
"Not specified" rather than being invented.

## Notes

- Community URL is a marked placeholder in `site content/content.json`
  (`placeholder.community_url`).
- The brief specifies white text on the aqua primary button. That pairing is
  low-contrast (~2:1); it is implemented as specified. Change
  `color.onSurface` usage on `.button-primary` in `chassis/assets/site.css`
  if you want dark text on aqua instead.
- Provider marks are vendored Simple Icons (CC0) under `chassis/assets/icons/`.

## Verify

```
python chassis/build.py     # writes dist/
python -m http.server 8081 --directory dist
```

Then open `/`, `/deals/`, `/offers/`, `/playbooks/`, `/about/`, `/community/`.
Staged blocks render at `dist-staging/<bucket>/<slug>/` after
`python chassis/build.py --staging`.
