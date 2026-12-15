#!/usr/bin/env node
/**
 * Siterip dedupe — drop duplicates before anything is fetched or normalized.
 *
 *   node pipeline/dedupe.mjs --in candidates.json                 # report only
 *   node pipeline/dedupe.mjs --in candidates.json --update       # write unique + record seen
 *   node pipeline/dedupe.mjs --seed                              # rebuild the ledger from live content
 *
 * Every entry gets a tag signature (provider, name, category/type, explicit
 * tags, link domain). An incoming entry is a duplicate when it shares a hard
 * key (URL or slug) with something already seen, or when its tag signature is
 * near-identical to one — that catches the same program reached through a
 * different aggregator URL.
 */

import { readFileSync, writeFileSync, existsSync, mkdirSync, readdirSync } from "node:fs";
import { resolve, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const V2 = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const SEEN = resolve(V2, "state", "seen.json");
const TAG_THRESHOLD = 0.75;

const STOPWORDS = new Set([
  "the", "a", "an", "for", "and", "or", "of", "to", "in", "on", "with", "your", "you",
  "our", "are", "is", "as", "at", "by", "from", "up", "into", "over", "per", "via",
  "get", "use", "using", "all", "any", "new", "best", "top", "more", "most", "than",
  "then", "that", "this", "these", "those", "it", "its", "be", "been", "has", "have",
]);

function usage() {
  console.log(`Siterip dedupe

Usage:
  node pipeline/dedupe.mjs --in <file> [--update] [--out <file>]
  node pipeline/dedupe.mjs --seed

Options:
  --in <file>    candidates.json | processor output | plain array
  --update       write unique entries to --out and append them to state/seen.json
  --out <file>   Default: stdout
  --seed         rebuild state/seen.json from the live asset content
  --seen <file>  Default: state/seen.json`);
}

function parseArgs(argv) {
  const args = {};
  for (let i = 0; i < argv.length; i += 1) {
    const t = argv[i];
    if (t === "--help") { args.help = true; continue; }
    if (t === "--in") { args.in = argv[++i]; continue; }
    if (t === "--out") { args.out = argv[++i]; continue; }
    if (t === "--seen") { args.seen = argv[++i]; continue; }
    if (t === "--origin") { (args.origins ||= []).push(argv[++i]); continue; }
    if (t === "--update") { args.update = true; continue; }
    if (t === "--seed") { args.seed = true; continue; }
    throw new Error(`Unknown argument: ${t}`);
  }
  args.seen ||= SEEN;
  return args;
}

// ------------------------------------------------------------- signature ----
function tokenize(value) {
  return String(value || "").toLowerCase()
    .replace(/[^a-z0-9]+/g, " ")
    .split(" ")
    .filter((t) => t.length > 2 && !STOPWORDS.has(t));
}

function urlKey(url) {
  try {
    const u = new URL(String(url).trim());
    return `${u.hostname.replace(/^www\./, "")}${u.pathname.replace(/\/+$/, "")}`.toLowerCase();
  } catch { return ""; }
}

function domainOf(url) {
  try { return new URL(String(url)).hostname.replace(/^www\./, "").toLowerCase(); } catch { return ""; }
}

function slugify(value) {
  return String(value).toLowerCase().replace(/&/g, "and").replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "").slice(0, 80);
}

/** Pull the same facts out of a candidate, a canonical record, or a playbook. */
export function pick(entry) {
  const provider = entry?.provider?.name || entry?.provider || entry?.vendor || "";
  const name = entry?.name || entry?.title || entry?.program || "";
  const category = entry?.category || entry?.classification?.category || entry?.type || entry?.kind || "";
  const tags = entry?.tags || entry?.classification?.tags || [];
  const url = entry?.sourceUrl || entry?.source_url || entry?.url
    || entry?.repoUrl || entry?.provider?.sourceUrl || "";
  return { provider: String(provider), name: String(name), category: String(category), tags, url: String(url) };
}

export function signature(entry, originHosts = null) {
  const { provider, name, category, tags, url } = pick(entry);
  const providerTokens = tokenize(provider);
  const nameTokens = tokenize(name);
  const tagSet = new Set([
    ...providerTokens,
    ...nameTokens,
    ...tokenize(category),
    ...tags.flatMap((t) => tokenize(t)),
  ]);
  // name-only signature: survives a provider rename or a different listing URL
  const nameKey = nameTokens.join(" ");
  const host = domainOf(url);
  // A URL on the same host as the page we discovered it from is the page
  // pointing at itself (an aggregator listing every program), not the vendor's
  // own site. It must never be used as identity.
  const selfRef = Boolean(originHosts && host && originHosts.has(host));
  return {
    tags: [...tagSet].sort(),
    provider: providerTokens.join(" "),
    nameKey,
    urlKey: urlKey(url),
    slugKey: slugify(`${provider} ${name}`),
    domain: host,
    selfRef,
  };
}

function jaccard(a, b) {
  if (!a.length || !b.length) return 0;
  const set = new Set(b);
  const hit = a.filter((t) => set.has(t)).length;
  return hit / (a.length + b.length - hit);
}

/**
 * Returns null, or {reason, score, matched}.
 * Hard keys first (certain), then tag similarity (needs shared provider so that
 * two generically-named programs do not collapse into one).
 */
export function findDuplicate(entrySig, seenList) {
  for (const s of seenList) {
    if (!entrySig.selfRef && !s.selfRef && entrySig.urlKey && entrySig.urlKey === s.urlKey) {
      return { reason: "same url", score: 1, matched: s.slug || s.slugKey };
    }
    if (entrySig.slugKey && entrySig.slugKey === s.slugKey) {
      return { reason: "same slug", score: 1, matched: s.slug || s.slugKey };
    }
    if (entrySig.provider && entrySig.provider === s.provider) {
      const score = jaccard(entrySig.tags, s.tags);
      if (score >= TAG_THRESHOLD) {
        return { reason: `tag overlap ${(score * 100).toFixed(0)}%`, score, matched: s.slug || s.slugKey };
      }
    }
    // Same name on the same domain is only meaningful for the SAME provider:
    // a directory can carry identical value strings for different vendors.
    if (entrySig.nameKey && entrySig.nameKey === s.nameKey
        && entrySig.domain && entrySig.domain === s.domain
        && entrySig.provider && entrySig.provider === s.provider) {
      return { reason: "same name on same domain", score: 1, matched: s.slug || s.slugKey };
    }
  }
  return null;
}

export function dedupe(entries, seenList, originHosts = null) {
  const unique = [];
  const duplicates = [];
  // The pool grows as we accept entries, so a batch containing two listings of
  // the same program collapses to one even on its first-ever run.
  const pool = [...seenList];
  for (const entry of entries) {
    const sig = signature(entry, originHosts);
    const hit = findDuplicate(sig, pool);
    if (hit) {
      duplicates.push({ entry: pick(entry), ...hit });
      continue;
    }
    unique.push(entry);
    pool.push(seenEntryFrom(entry, "batch", originHosts));
  }
  return { unique, duplicates };
}

// ------------------------------------------------------------------ io -----
function readJson(path, fallback = null) {
  try { return JSON.parse(readFileSync(path, "utf8")); } catch { return fallback; }
}

/** Accept a plain array, {candidates}, or a bucketed processor output. */
export function extractEntries(data) {
  if (Array.isArray(data)) return data;
  if (Array.isArray(data?.candidates)) return data.candidates;
  if (data?.buckets) return [
    ...(data.buckets.deals || []), ...(data.buckets.offers || []), ...(data.buckets.playbooks || []),
  ];
  if (Array.isArray(data?.items)) return data.items;
  return [];
}

function seenEntryFrom(entry, origin, originHosts = null) {
  const { provider, name } = pick(entry);
  return {
    slug: entry.id || entry.slug || slugify(name || provider),
    ...signature(entry, originHosts),
    provider, name,
    firstSeen: new Date().toISOString(),
    origin,
  };
}

function loadSeen(path) {
  const data = readJson(path, { entries: [] });
  return Array.isArray(data.entries) ? data.entries : [];
}

function writeSeen(path, entries) {
  mkdirSync(dirname(path), { recursive: true });
  writeFileSync(path, JSON.stringify({ entries }, null, 2) + "\n");
}

/** Rebuild the ledger from what is already live, so nothing live is re-offered. */
function seed() {
  const rows = [];
  // Detail records carry the fuller facts; index rows are the fallback.
  for (const dir of ["deals", "offers", "playbooks"]) {
    const d = resolve(V2, "asset content", dir);
    if (!existsSync(d)) continue;
    for (const f of readdirSync(d).filter((f) => f.endsWith(".json"))) rows.push(readJson(resolve(d, f), {}));
  }
  const covered = new Set(rows.map((r) => r.slug));
  for (const file of ["deals.json", "offers.json", "playbooks.json"]) {
    for (const row of readJson(resolve(V2, "asset content", file), []) || []) {
      if (!covered.has(row.slug)) rows.push(row);
    }
  }
  const entries = rows.filter((r) => r && (r.name || r.provider || r.sourceUrl))
    .map((r) => seenEntryFrom(r, "seed"));
  writeSeen(SEEN, entries);
  console.log(`Seeded ${entries.length} entr(ies) into ${SEEN}`);
  return entries.length;
}

// ----------------------------------------------------------------- main ----
async function main() {
  const args = parseArgs(process.argv.slice(2));
  if (args.help) { usage(); return; }
  if (args.seed) { seed(); return; }
  if (!args.in) throw new Error("--in <file> is required (or use --seed).");

  const data = readJson(args.in);
  if (!data) throw new Error(`Cannot read ${args.in}`);
  const entries = extractEntries(data);
  const seen = loadSeen(args.seen);

  // Hosts we discovered this batch on. A candidate pointing at one of them is
  // an aggregator self-link, not a vendor site.
  const originHosts = new Set();
  for (const o of args.origins || []) {
    const h = domainOf(o);
    if (h) originHosts.add(h);
  }
  for (const s of [data?.source, data?.sources, data?.run?.inputs].flat()) {
    if (typeof s === "string" && /^https?:/.test(s)) {
      const h = domainOf(s);
      if (h) originHosts.add(h);
    }
  }

  const { unique, duplicates } = dedupe(entries, seen, originHosts);

  console.log(`${entries.length} in · ${unique.length} new · ${duplicates.length} duplicate(s)`);
  for (const d of duplicates) {
    console.log(`  dup  ${(d.entry.name || d.entry.provider || "(unnamed)").slice(0, 44).padEnd(44)} ${d.reason} -> ${d.matched}`);
    if (d.entry.url) console.log(`       ${d.entry.url}`);
  }

  if (args.update) {
    const additions = unique.map((e) => seenEntryFrom(e, args.in));
    writeSeen(args.seen, [...seen, ...additions]);
    if (args.out) {
      mkdirSync(dirname(args.out), { recursive: true });
      writeFileSync(args.out, JSON.stringify({ unique, duplicates }, null, 2) + "\n");
    }
    console.log(`ledger: ${seen.length} -> ${seen.length + additions.length}`);
  } else if (args.out) {
    mkdirSync(dirname(args.out), { recursive: true });
    writeFileSync(args.out, JSON.stringify({ unique, duplicates }, null, 2) + "\n");
  } else {
    console.log(JSON.stringify(unique, null, 2));
  }
}

const isMain = process.argv[1] && resolve(process.argv[1]) === resolve(fileURLToPath(import.meta.url));
if (isMain) main().catch((e) => { console.error(`dedupe: ${e.message}`); process.exitCode = 1; });

export { seed, loadSeen, writeSeen, seenEntryFrom, urlKey, tokenize, domainOf };
