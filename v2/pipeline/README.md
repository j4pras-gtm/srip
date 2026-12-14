# Siterip deal pipeline

`deal-processor.mjs` converts one or many deal sources into a **site-agnostic
canonical JSON** format, and `import-canonical.mjs` lands the result in the
site's data layer. Nothing in the canonical output is specific to this design:
no theme names, card fields, routes, nav labels or community links.

## Files

| File | Role |
|---|---|
| `deal-processor.mjs` | discover → fetch official page → LLM normalize → canonical JSON |
| `canonical-deal.schema.json` | validation contract for each item (presentation-neutral) |
| `import-canonical.mjs` | canonical (or `siterip` adapter) JSON → `asset content/deals/` |

## Runtime

The LLM steps use the Manus runtime. `manus-node` is not required for
`--dry-run`, which parses and fetches with plain `node`.

- LLM library: `--llm-lib <path>` or `SITERIP_LLM_LIB`. Default is the Manus
  path `/home/ubuntu/skills/builtin-llm-models/lib/llm.mjs`.
- Without the library the script fails with a clear message; `--dry-run`
  always works.

Verified in this repository: `node deal-processor.mjs --input <url> --dry-run`
runs under Node 24 and writes candidates.

## Run it

```bash
# discovery + normalization (needs the LLM library)
manus-node pipeline/deal-processor.mjs \
  --input https://github.com/dakshshah96/awesome-startup-credits \
  --format canonical \
  --out pipeline/out/deals-canonical.json \
  --limit 5

# parse and fetch only — no LLM calls
node pipeline/deal-processor.mjs \
  --input https://github.com/dakshshah96/awesome-startup-credits \
  --dry-run --out pipeline/out/candidates.json

# direct provider page
node pipeline/deal-processor.mjs \
  --input https://mixpanel.com/startups/ \
  --out pipeline/out/mixpanel-canonical.json

# site adapter format (same fields the importer expects)
manus-node pipeline/deal-processor.mjs \
  --input https://github.com/dakshshah96/awesome-startup-credits \
  --format siterip --out pipeline/out/deals-siterip.json
```

## Inputs

Direct provider/deal URL · GitHub README or any Markdown/HTML aggregator ·
local `.md` / `.html` / `.txt` / `.json` / `.csv` list · multiple `--input`
values in one run.

Aggregators are treated as discovery only. Each candidate's official page is
fetched separately and is the source of truth for value, duration, eligibility,
benefits, restrictions, region and redemption. Catalog claims that disagree with
the official page are preserved as `conflicts`, never overwritten.

## Options

| Flag | Effect |
|---|---|
| `--format canonical` | default neutral format |
| `--format siterip` | site adapter (alias: `startupcredits`) |
| `--model <id>` | default `gpt-6-luna`; use `gpt-6.1-sol` for higher-judgment batches |
| `--workers <n>` | 2–8, default 4 |
| `--limit <n>` | cap candidates from a large aggregator |
| `--category <name>` | hint for a direct URL (official page decides) |
| `--official-url <url>` | force the validation page for a discovery link |
| `--llm-lib <path>` | override the LLM library location |
| `--dry-run` | parse and fetch, skip LLM calls |

## Import into the site

```bash
node pipeline/import-canonical.mjs --in pipeline/out/deals-canonical.json
```

Rules the importer enforces:

- **Human review gates publication.** An item is published only when
  `review.humanReviewRequired` is `false` and the status is `verified`.
  Everything else is written to `asset content/review/<slug>.json` — queued,
  never published silently.
- **Provenance is preserved.** `provenance`, `conflicts`, `placeholders` and
  `confidence` are carried through unchanged.
- **Existing records are never overwritten** unless `--force` is passed.
- Use `--dry-run` to preview `published / queued / skipped / failed` counts.

After importing, rebuild: `python chassis/build.py`.

## Quality behavior

Strict JSON-schema LLM responses · details copy must be 130–190 words · dedupe by
source URL · failed candidates recorded without discarding successes · every
result defaults to human review · unconfirmed facts become `Not specified` plus a
placeholder · an aggregator or README is never treated as final proof.
