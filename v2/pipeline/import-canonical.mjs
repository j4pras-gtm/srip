#!/usr/bin/env node
/**
 * Siterip canonical-deal importer.
 *
 * Reads the canonical output of deal-processor.mjs (or its `siterip` adapter
 * output) and lands records in the site's data layer:
 *
 *   asset content/deals/<slug>.json   full record (detail page)
 *   asset content/deals.json          catalog index (rebuilt)
 *   asset content/review/<slug>.json  items still flagged for human review
 *
 * Rules:
 * - A record is published only when review.humanReviewRequired is false and the
 *   review status is `verified`. Everything else is queued for review, never
 *   published silently.
 * - Provenance, conflicts and placeholders are preserved verbatim.
 * - Existing records are never overwritten unless --force is passed.
 *
 * Usage:
 *   node pipeline/import-canonical.mjs --in deals-canonical.json [--force] [--dry-run]
 */

import { readFile, writeFile, mkdir, readdir } from "node:fs/promises";
import { existsSync } from "node:fs";
import { createHash } from "node:crypto";
import { resolve, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const DEALS = resolve(ROOT, "asset content/deals");
const INDEX = resolve(ROOT, "asset content/deals.json");
const REVIEW = resolve(ROOT, "asset content/review");
const STAGING = resolve(ROOT, "asset content/staging");

const CATEGORY_LABELS = {
  cloud: "Cloud & infra", ai: "AI & data", devtools: "Developer tools",
  growth: "Growth & ops", bundle: "Bundles", "startup-program": "Startup program",
  analytics: "Analytics", business: "Business suites", other: "Other",
};

const CATEGORY_KEYS = {
  "cloud & infra": "cloud", "cloud credits": "cloud", "cloud infrastructure": "cloud",
  "ai & data": "ai", "analytics": "analytics", "developer tools": "devtools",
  "growth & ops": "growth", "bundles": "bundle",
};

function parseArgs(argv) {
  const args = { inputs: [], force: false, dryRun: false, stage: false, batch: "" };
  for (let i = 0; i < argv.length; i += 1) {
    const t = argv[i];
    if (t === "--in" || t === "-i") args.inputs.push(argv[++i]);
    else if (t === "--force") args.force = true;
    else if (t === "--dry-run") args.dryRun = true;
    else if (t === "--stage") args.stage = true;
    else if (t === "--batch") args.batch = argv[++i] || "";
    else if (t === "--help" || t === "-h") { args.help = true; }
    else throw new Error(`Unknown argument: ${t}`);
  }
  if (!args.inputs.length && !args.help) throw new Error("At least one --in is required.");
  return args;
}

const usage = () => console.log(`Siterip canonical-deal importer

Usage:
  node pipeline/import-canonical.mjs --in <canonical.json> [--force] [--dry-run]

Accepts either deal-processor output shape:
  canonical   { schemaVersion, run, items: [...] }
  siterip     { meta, records: [...] }

Items that still require human review are written to
asset content/review/<slug>.json instead of being published.`);

function slugify(value) {
  return String(value || "").toLowerCase().replace(/&/g, "and")
    .replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 80);
}

function categoryKeyFor(category) {
  const key = String(category || "").trim().toLowerCase();
  return CATEGORY_KEYS[key] || key.replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "other";
}

/** canonical item -> site record */
function fromCanonical(item, importedFrom) {
  const slug = slugify(item.id || item.name);
  return {
    slug,
    provider: item.provider?.name || "",
    name: item.name || slug,
    headline: item.headline || item.summary || "",
    description: item.summary || "",
    value: item.value?.raw || "Not specified",
    valueLabel: item.value?.label || "",
    category: CATEGORY_LABELS[categoryKeyFor(item.classification?.category)] || item.classification?.category || "Other",
    categoryKey: categoryKeyFor(item.classification?.category),
    duration: item.terms?.duration || "Not specified",
    stage: item.classification?.stage || "Not specified",
    region: item.classification?.region || "Not specified",
    eligibility: item.terms?.eligibility || "",
    benefits: item.terms?.benefits || [],
    restrictions: item.terms?.restrictions || [],
    tags: item.classification?.tags || [],
    overview: item.content?.overview || item.summary || "",
    details: item.content?.details || "",
    sourceUrl: item.redemption?.sourceUrl || item.provider?.sourceUrl || "",
    applyUrl: item.redemption?.url || item.redemption?.sourceUrl || "",
    applyLabel: item.redemption?.label || "Visit official site",
    featured: false,
    tone: "cloud",
    status: item.review?.status || "review_required",
    verified: item.review?.status === "verified" && item.review?.humanReviewRequired === false,
    logo: null,
    provenance: item.provenance || {},
    conflicts: item.review?.conflicts || [],
    placeholders: item.review?.placeholders || [],
    confidence: item.review?.confidence || "medium",
    humanReviewRequired: item.review?.humanReviewRequired !== false,
    importedAt: new Date().toISOString(),
    importedFrom,
  };
}

const BUCKET_DIR = { deals: "deals", offers: "offers", playbooks: "playbooks" };
const BUCKET_INDEX = { deals: "deals.json", offers: "offers.json", playbooks: "playbooks.json" };

/** canonical playbook -> site playbook record */
function fromPlaybook(item, importedFrom) {
  const slug = slugify(item.id || item.name);
  return {
    slug,
    provider: item.provider?.name || "",
    name: item.name || slug,
    type: item.type || "Tool",
    description: item.description || "",
    intro: item.description || "",
    command: item.installCommand || "",
    repoUrl: item.repoUrl || "",
    sourceUrl: item.sourceUrl || item.provider?.sourceUrl || "",
    tags: item.tags || [],
    sections: (item.sections || []).map((s) => ({ title: s.title, body: s.body || "" })),
    status: item.review?.status || "review_required",
    verified: false,
    logo: null,
    conflicts: item.review?.conflicts || [],
    placeholders: item.review?.placeholders || [],
    confidence: item.review?.confidence || "medium",
    humanReviewRequired: item.review?.humanReviewRequired !== false,
    provenance: item.provenance || {},
    importedAt: new Date().toISOString(),
    importedFrom,
  };
}

function indexRow(bucket, r) {
  if (bucket === "playbooks") {
    return {
      slug: r.slug, name: r.name, type: r.type, tags: r.tags || [],
      description: r.description || "", command: r.command || "",
      repoUrl: r.repoUrl || "", sourceUrl: r.sourceUrl || "", status: r.status,
    };
  }
  return {
    slug: r.slug, provider: r.provider, name: r.name,
    value: r.value, valueLabel: r.valueLabel,
    category: r.category, categoryKey: r.categoryKey,
    duration: r.duration, description: r.description,
    tags: r.tags, status: r.status, verified: r.verified,
    featured: r.featured, sourceUrl: r.sourceUrl,
    logo: r.logo, brand: r.brand || null,
  };
}

/** siterip adapter record -> site record (pass-through, normalized keys) */
function fromAdapter(record, importedFrom) {
  const slug = slugify(record.slug || record.name);
  return {
    slug,
    provider: record.provider || "",
    name: record.name || slug,
    headline: record.headline || record.description || "",
    description: record.description || "",
    value: record.value || "Not specified",
    valueLabel: record.valueLabel || "",
    category: record.category || "Other",
    categoryKey: record.categoryKey || categoryKeyFor(record.category),
    duration: record.duration || "Not specified",
    stage: record.stage || "Not specified",
    region: record.region || "Not specified",
    eligibility: record.eligibility || "",
    benefits: record.benefits || [],
    restrictions: record.restrictions || [],
    tags: record.tags || [],
    overview: record.overview || record.description || "",
    details: record.details || "",
    sourceUrl: record.sourceUrl || "",
    applyUrl: record.applyUrl || record.sourceUrl || "",
    applyLabel: record.applyLabel || "Visit official site",
    featured: Boolean(record.featured),
    tone: record.tone || "cloud",
    status: record.status || record.reviewStatus || "review_required",
    verified: record.status === "verified",
    logo: record.logo || null,
    conflicts: record.conflicts || [],
    placeholders: record.placeholders || [],
    confidence: record.confidence || "medium",
    humanReviewRequired: record.status !== "verified",
    importedAt: new Date().toISOString(),
    importedFrom,
  };
}

async function readIndex(name = "deals.json") {
  const p = resolve(ROOT, "asset content", name);
  if (!existsSync(p)) return [];
  const parsed = JSON.parse(await readFile(p, "utf8"));
  return Array.isArray(parsed) ? parsed : [];
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  if (args.help) { usage(); return; }

  await mkdir(DEALS, { recursive: true });
  await mkdir(REVIEW, { recursive: true });
  const indexes = {
    deals: new Map((await readIndex("deals.json")).map((r) => [r.slug, r])),
    offers: new Map((await readIndex("offers.json")).map((r) => [r.slug, r])),
    playbooks: new Map((await readIndex("playbooks.json")).map((r) => [r.slug, r])),
  };

  const stats = { published: 0, queued: 0, skipped: 0, failed: 0, staged: 0 };
  const failures = [];

  for (const input of args.inputs) {
    const path = resolve(input);
    if (!existsSync(path)) { failures.push({ input, error: "file not found" }); continue; }
    const data = JSON.parse(await readFile(path, "utf8"));
    const source = path;
    const items = Array.isArray(data) ? data.map((i) => ({ item: i, map: fromCanonical, bucket: "deals" }))
      : data.buckets ? [
          ...(data.buckets.deals || []).map((i) => ({ item: i, map: fromCanonical, bucket: "deals" })),
          ...(data.buckets.offers || []).map((i) => ({ item: i, map: fromCanonical, bucket: "offers" })),
          ...(data.buckets.playbooks || []).map((i) => ({ item: i, map: fromPlaybook, bucket: "playbooks" })),
        ]
      : data.items ? data.items.map((i) => ({ item: i, map: fromCanonical, bucket: "deals" }))
        : data.records ? data.records.map((r) => ({ item: r, map: fromAdapter, bucket: "deals" }))
          : [];
    if (!items.length) {
      if (Array.isArray(data?.candidates)) {
        failures.push({ input, error: "dry-run candidate file — run the processor without --dry-run to produce importable items" });
      } else {
        failures.push({ input, error: "no items or records found" });
      }
    }

    for (const { item, map, bucket = "deals" } of items) {
      const dir = BUCKET_DIR[bucket] || "deals";
      let record;
      try { record = map(item, source); } catch (e) { stats.failed++; failures.push({ input, slug: item?.id || item?.slug, error: e.message }); continue; }
      const dest = resolve(ROOT, "asset content", dir, `${record.slug}.json`);
      const reviewRequired = record.humanReviewRequired;

      if (args.stage) {
        const sDir = resolve(STAGING, dir);
        const prev = existsSync(resolve(sDir, `${record.slug}.state.json`))
          ? JSON.parse(await readFile(resolve(sDir, `${record.slug}.state.json`), "utf8")) : {};
        const iteration = (Number(prev.iteration) || 0) + 1;
        const hash = createHash("sha256").update(JSON.stringify(record)).digest("hex");
        stats.staged++;
        if (args.dryRun) continue;
        await mkdir(sDir, { recursive: true });
        await writeFile(resolve(sDir, `${record.slug}.json`), JSON.stringify(record, null, 2) + "\n");
        await writeFile(resolve(sDir, `${record.slug}.state.json`), JSON.stringify({
          slug: record.slug, state: "pending", iteration,
          batch: args.batch || prev.batch || "",
          contentHash: `sha256:${hash}`,
          note: prev.note || "", pr: prev.pr || "",
          updatedAt: new Date().toISOString(),
        }, null, 2) + "\n");
        continue;
      }

      if (reviewRequired) {
        stats.queued++;
        if (!args.dryRun) {
          await mkdir(REVIEW, { recursive: true });
          await writeFile(resolve(REVIEW, dir, `${record.slug}.json`), JSON.stringify(record, null, 2) + "\n");
        }
        continue;
      }
      if (existsSync(dest) && !args.force) { stats.skipped++; continue; }
      stats.published++;
      if (args.dryRun) continue;
      await mkdir(resolve(ROOT, "asset content", dir), { recursive: true });
      await writeFile(dest, JSON.stringify(record, null, 2) + "\n");
      indexes[bucket].set(record.slug, indexRow(bucket, record));
    }
  }

  if (!args.dryRun) {
    for (const [bucket, map] of Object.entries(indexes)) {
      if (!map.size) continue;
      await writeFile(resolve(ROOT, "asset content", BUCKET_INDEX[bucket]),
        JSON.stringify([...map.values()], null, 2) + "\n");
    }
  }
  console.log(`import: published=${stats.published} staged=${stats.staged} queued_for_review=${stats.queued} skipped_existing=${stats.skipped} failed=${stats.failed}${args.dryRun ? " (dry run)" : ""}`);
  if (failures.length) console.log(JSON.stringify(failures, null, 2));
}

main().catch((e) => { console.error(`import-canonical: ${e.message}`); process.exitCode = 1; });
