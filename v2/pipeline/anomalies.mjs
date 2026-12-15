#!/usr/bin/env node
/**
 * Siterip anomaly flags — things a reviewer should see before accepting.
 *
 *   node pipeline/anomalies.mjs                 # scan live content + staged blocks
 *   node pipeline/anomalies.mjs --in <file>     # scan a candidate batch instead
 *
 * Writes v2/state/anomalies.json. Flags are advisory: nothing is dropped or
 * changed here. Rules:
 *   duplicate_url   the same page URL on more than one entry, different deals
 *                   (a repeated URL is more likely two real deals than one
 *                   duplication — so this asks for a look, not a delete)
 *   shared_domain  several distinct entries pointing at one domain
 *   third_party     entry ingested from a third-party listing rather than the
 *                   vendor's own page
 */

import { readFileSync, writeFileSync, existsSync, mkdirSync, readdirSync } from "node:fs";
import { resolve, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { signature, pick, urlKey } from "./dedupe.mjs";
import { loadClasses } from "./source-class.mjs";

const V2 = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const OUT = resolve(V2, "state", "anomalies.json");
const DEAL_BUCKETS = new Set(["deals", "offers", ""]);

function usage() {
  console.log(`Siterip anomalies

Usage:
  node pipeline/anomalies.mjs [--in <file>] [--out <file>]

Options:
  --in <file>    scan a candidate batch (array | {candidates} | {buckets})
  --out <file>   Default: state/anomalies.json`);
}

function parseArgs(argv) {
  const args = {};
  for (let i = 0; i < argv.length; i += 1) {
    const t = argv[i];
    if (t === "--help") { args.help = true; continue; }
    if (t === "--in") { args.in = argv[++i]; continue; }
    if (t === "--out") { args.out = argv[++i]; continue; }
    throw new Error(`Unknown argument: ${t}`);
  }
  args.out ||= OUT;
  return args;
}

/** Live records plus anything waiting in staging, each tagged with its bucket. */
function collectLiveAndStaged() {
  const rows = [];
  for (const bucket of ["deals", "offers", "playbooks"]) {
    for (const [root, phase] of [
      [resolve(V2, "asset content"), "live"],
      [resolve(V2, "asset content", "staging"), "staged"],
    ]) {
      const dir = resolve(root, bucket);
      if (!existsSync(dir)) continue;
      for (const f of readdirSync(dir).filter((f) => f.endsWith(".json"))) {
        const rec = readJson(resolve(dir, f));
        if (rec && (rec.name || rec.provider)) rows.push({ ...rec, _bucket: bucket, _phase: phase });
      }
    }
  }
  return rows;
}

function readJson(p, fallback = null) {
  try { return JSON.parse(readFileSync(p, "utf8")); } catch { return fallback; }
}

export function flagAnomalies(entries) {
  const flags = [];
  const classes = loadClasses();
  const byUrl = new Map();
  const byDomain = new Map();

  for (const e of entries) {
    const { provider, name, url } = pick(e);
    const sig = signature(e);
    const slug = e.slug || e.id || slugify(name || provider);
    const row = { slug, bucket: e._bucket || "", phase: e._phase || "", name, provider, url };

    if (url && !sig.selfRef) {
      const k = urlKey(url);
      if (k) (byUrl.get(k) || byUrl.set(k, []).get(k)).push(row);
    }
    if (sig.domain) {
      (byDomain.get(sig.domain) || byDomain.set(sig.domain, []).get(sig.domain)).push(row);
    }
    if (e.thirdParty) {
      flags.push({
        type: "third_party", severity: "info", slugs: [slug],
        detail: `${name || provider} was ingested from a third-party listing, not the vendor's own page.`,
      });
    }
    // Anything a reviewer has since taught us about this host also gets flagged.
    const learned = classes[sig.domain];
    if (learned && learned.kind === "third_party") {
      flags.push({
        type: "third_party", severity: "info", slugs: [slug], host: sig.domain,
        detail: `${sig.domain} is a known third-party source (${learned.evidence}).`,
      });
    }
  }

  for (const [k, rows] of byUrl) {
    const slugs = [...new Set(rows.map((r) => r.slug))];
    if (slugs.length > 1) {
      flags.push({
        type: "duplicate_url", severity: "review", urlKey: k, slugs,
        detail: `the same page URL is used by ${slugs.length} different entries (${slugs.join(", ")}). Likely two real deals — check that neither is a mis-pulled listing.`,
      });
    }
  }

  for (const [host, rows] of byDomain) {
    // Playbooks legitimately share a publisher's hub; the anomaly the reviewer
    // cares about is several distinct DEALS pointing at one domain.
    const dealRows = rows.filter((r) => DEAL_BUCKETS.has(r.bucket));
    const distinct = [...new Set(dealRows.map((r) => `${r.provider}|${r.name}`))];
    if (distinct.length > 1) {
      flags.push({
        type: "shared_domain", severity: "review", host,
        slugs: [...new Set(dealRows.map((r) => r.slug))],
        detail: `${distinct.length} distinct entries point at ${host}.`,
      });
    }
  }

  const order = { warn: 0, review: 1, info: 2 };
  flags.sort((a, b) => order[a.severity] - order[b.severity]);
  return flags;
}

function slugify(value) {
  return String(value).toLowerCase().replace(/&/g, "and").replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "").slice(0, 80);
}

function entriesFrom(data) {
  if (Array.isArray(data)) return data;
  if (Array.isArray(data?.candidates)) return data.candidates;
  if (data?.buckets) return [...(data.buckets.deals || []), ...(data.buckets.offers || []), ...(data.buckets.playbooks || [])];
  if (Array.isArray(data?.items)) return data.items;
  return [];
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  if (args.help) { usage(); return; }

  const entries = args.in ? entriesFrom(readJson(args.in)) : collectLiveAndStaged();
  if (!entries.length) { console.log("No entries to check."); return; }

  const flags = flagAnomalies(entries);
  const counts = flags.reduce((acc, f) => ({ ...acc, [f.severity]: (acc[f.severity] || 0) + 1 }), {});
  mkdirSync(dirname(args.out), { recursive: true });
  writeFileSync(args.out, JSON.stringify({ generatedAt: new Date().toISOString(), scanned: entries.length, counts, flags }, null, 2) + "\n");

  console.log(`${entries.length} entr(ies) · ${flags.length} flag(s)${Object.keys(counts).length ? ` (${Object.entries(counts).map(([k, v]) => `${k} ${v}`).join(", ")})` : ""}`);
  for (const f of flags) console.log(`  [${f.severity}] ${f.type}: ${f.detail}`);
  console.log(`wrote ${args.out}`);
}

const isMain = process.argv[1] && resolve(process.argv[1]) === resolve(fileURLToPath(import.meta.url));
if (isMain) main().catch((e) => { console.error(`anomalies: ${e.message}`); process.exitCode = 1; });

export { collectLiveAndStaged };
