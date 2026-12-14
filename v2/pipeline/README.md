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

The LLM steps only need an **OpenAI-compatible `chat()`**. `deal-processor.mjs`
imports a `LlmClient` and calls `llm.chat({model, messages, max_completion_tokens,
response_format})`, expecting `{choices:[{message:{content}}]}` — so any
OpenAI-compatible endpoint can back it.

`pipeline/lib/llm-openai-compat.mjs` is that adapter. Configure with env or
constructor: `SITERIP_LLM_BASE`, `SITERIP_LLM_KEY`, `SITERIP_LLM_MODEL`. It falls
back to `HERMES_PROVIDER_CUSTOM_*_API_KEY` / `DEEPINFRA_API_KEY`, so an existing
Hermes install needs no new secret. `manus-node` and its default library still
work; pass `--llm-lib pipeline/lib/llm-openai-compat.mjs` to use anything else.

Verified live against a real provider page: the processor fetched
`https://mixpanel.com/startups/`, LongCat-2.5 normalized it through the adapter,
and the output validated against `canonical-deal.schema.json` (no missing or extra
required keys) — 136-word details, 16 benefits, 6 restrictions, provenance kept.

`--dry-run` needs no LLM at all and runs under plain `node`.

## Segmented runs (deals + offers + playbooks)

`--type auto` classifies every candidate before normalizing it, then emits one
bucketed file. Heuristics catch obvious repositories/skill packs first; the LLM
only classifies what the heuristics can't place.

```bash
node pipeline/deal-processor.mjs \
  --input https://github.com/dakshshah96/awesome-startup-credits \
  --input https://example.com/open-source \
  --type auto --format canonical \
  --out pipeline/out/segmented.json
# -> { run: { counts: { deals, offers, playbooks } },
#      buckets: { deals: [...], offers: [...], playbooks: [...] } }
```

`--type deal|offer|playbook` forces a bucket and keeps the flat output.

Import routes each bucket to its own staging directory:

```bash
node pipeline/import-canonical.mjs --in pipeline/out/segmented.json --stage --batch batch-2026-12-15-1
# asset content/staging/deals/<slug>.json
# asset content/staging/offers/<slug>.json
# asset content/staging/playbooks/<slug>.json
```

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
| `--format siterip` | site adapter (alias: `startupcredits`) — note: the flag was documented but not parsed upstream; fixed here |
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
