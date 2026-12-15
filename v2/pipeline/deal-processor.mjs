#!/usr/bin/env node
/**
 * Siterip reusable deal processor.
 *
 * Run with:
 *   manus-node /absolute/path/tools/deal-processor.mjs --input <url-or-file> --out deals.json
 *
 * The script intentionally separates discovery from normalization:
 * 1. Parse direct URLs, Markdown/HTML aggregators, JSON arrays, or CSV lists.
 * 2. Use a structured LLM call to discover candidates when the source is an aggregator.
 * 3. Fetch each candidate's official page.
 * 4. Use a structured LLM call to normalize facts, write benchmark copy, and preserve conflicts/placeholders.
 */

import { readFile, writeFile } from "node:fs/promises";
import { existsSync } from "node:fs";
import { basename, extname, resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { assessThirdParty } from "./source-class.mjs";

// Manus runtime default. Override with --llm-lib; plain `node` works for --dry-run.
const DEFAULT_LLM_LIB = process.env.SITERIP_LLM_LIB || "/home/ubuntu/skills/builtin-llm-models/lib/llm.mjs";
const DEFAULT_MODEL = "gpt-6-luna";
const MAX_SOURCE_CHARS = 50000;
const MAX_PAGE_CHARS = 30000;
const DEFAULT_WORKERS = 4;

const categoryKeys = {
  "cloud & infra": "cloud",
  "cloud credits": "cloud",
  "cloud infrastructure": "cloud",
  "ai & data": "ai",
  "analytics": "analytics",
  "developer tools": "devtools",
  "bug tracking": "devtools",
  "business suites": "business",
  "growth & ops": "growth",
};

const discoverySchema = {
  type: "object",
  additionalProperties: false,
  properties: {
    candidates: {
      type: "array",
      items: {
        type: "object",
        additionalProperties: false,
        properties: {
          name: { type: "string" },
          provider: { type: "string" },
          source_url: { type: "string" },
          repository_description: { type: "string" },
          category_hint: { type: "string" },
        },
        required: ["name", "provider", "source_url", "repository_description", "category_hint"],
      },
    },
  },
  required: ["candidates"],
};

const dealSchema = {
  type: "object",
  additionalProperties: false,
  properties: {
    slug: { type: "string" },
    provider: { type: "string" },
    name: { type: "string" },
    headline: { type: "string" },
    value: { type: "string" },
    valueLabel: { type: "string" },
    category: { type: "string" },
    categoryKey: { type: "string" },
    duration: { type: "string" },
    description: { type: "string" },
    details: { type: "string" },
    overview: { type: "string" },
    stage: { type: "string" },
    region: { type: "string" },
    eligibility: { type: "string" },
    tags: { type: "array", items: { type: "string" } },
    benefits: { type: "array", items: { type: "string" } },
    restrictions: { type: "array", items: { type: "string" } },
    placeholders: { type: "array", items: { type: "string" } },
    featured: { type: "boolean" },
    tone: { type: "string" },
    status: { type: "string" },
    sourceUrl: { type: "string" },
    applyUrl: { type: "string" },
    applyLabel: { type: "string" },
    sourceDescription: { type: "string" },
    conflicts: { type: "array", items: { type: "string" } },
    confidence: { type: "string" },
    reviewStatus: { type: "string" },
  },
  required: [
    "slug", "provider", "name", "headline", "value", "valueLabel", "category", "categoryKey",
    "duration", "description", "details", "overview", "stage", "region", "eligibility", "tags",
    "benefits", "restrictions", "placeholders", "featured", "tone", "status", "sourceUrl",
    "applyUrl", "applyLabel", "sourceDescription", "conflicts", "confidence", "reviewStatus",
  ],
};

const typeSchema = {
  type: "object",
  additionalProperties: false,
  properties: {
    bucket: { type: "string", enum: ["deal", "offer", "playbook"] },
    confidence: { type: "string" },
    reason: { type: "string" },
  },
  required: ["bucket", "confidence", "reason"],
};

const playbookSchema = {
  type: "object",
  additionalProperties: false,
  properties: {
    slug: { type: "string" },
    name: { type: "string" },
    provider: { type: "string" },
    type: { type: "string" },
    description: { type: "string" },
    installCommand: { type: "string" },
    repoUrl: { type: "string" },
    tags: { type: "array", items: { type: "string" } },
    sections: {
      type: "array",
      items: {
        type: "object",
        additionalProperties: false,
        properties: { title: { type: "string" }, body: { type: "string" } },
        required: ["title", "body"],
      },
    },
    sourceUrl: { type: "string" },
    status: { type: "string" },
    reviewStatus: { type: "string" },
    sourceDescription: { type: "string" },
    conflicts: { type: "array", items: { type: "string" } },
    placeholders: { type: "array", items: { type: "string" } },
    confidence: { type: "string" },
  },
  required: ["slug", "name", "provider", "type", "description", "installCommand", "repoUrl", "tags", "sections", "sourceUrl", "status", "reviewStatus", "confidence"],
};

const BUCKETS = ["deal", "offer", "playbook"];
const BUCKET_DIR = { deal: "deals", offer: "offers", playbook: "playbooks" };
const BUCKET_LABEL = { deal: "Deal", offer: "Offer", playbook: "Playbook" };

function usage() {
  console.log(`Siterip AI deal processor

Usage:
  manus-node pipeline/deal-processor.mjs --input <source> [options]

Source forms:
  URL                  A direct deal/program page or an aggregator/repository page.
  .md / .html / .txt   Markdown, HTML, or text list containing links.
  .json                Array of {name, url, description?} or {source_url, ...} records.
  .csv                 Header-based list; url/source_url is required.
  Multiple sources     Repeat --input, or provide a newline-delimited file with URLs.

Options:
  --input <value>      Repeatable URL or local source file. Required.
  --out <file>         Output JSON path. Default: deals-output.json
  --model <id>         Live Manus model ID. Default: ${DEFAULT_MODEL}
  --workers <n>        Concurrent normalization calls. Default: ${DEFAULT_WORKERS}
  --limit <n>          Maximum discovered candidates. Default: all
  --format <name>      canonical (default), siterip, or the legacy startupcredits
                       adapter (accepted as an alias for siterip).
  --type <name>        auto (default: segment each candidate into deal|offer|playbook),
                       or force deal/offer/playbook. "auto" emits a bucketed file.
  --category <name>    Optional category hint for direct URLs.
  --official-url <url> Use with one direct URL to force the official source URL.
  --llm-lib <path>     Absolute path to Manus llm.mjs.
  --dry-run             Parse and fetch sources, but skip LLM calls.
  --help               Show this help.

The default output contains {schemaVersion, run, items, errors}. Each item is
presentation-neutral and includes provenance, conflicts, placeholders, confidence,
and review status for human review. Use --format siterip for the site adapter.`);
}

function parseArgs(argv) {
  const args = { inputs: [] };
  for (let i = 0; i < argv.length; i += 1) {
    const token = argv[i];
    if (token === "--") continue;
    if (token === "--help" || token === "-h") { args.help = true; continue; }
    if (token === "--dry-run") { args.dryRun = true; continue; }
    if (token === "--input" || token === "-i") { args.inputs.push(argv[++i]); continue; }
    if (token === "--out" || token === "-o") { args.out = argv[++i]; continue; }
    if (token === "--model") { args.model = argv[++i]; continue; }
    if (token === "--workers") { args.workers = Number(argv[++i]); continue; }
    if (token === "--limit") { args.limit = Number(argv[++i]); continue; }
    if (token === "--category") { args.category = argv[++i]; continue; }
    if (token === "--official-url") { args.officialUrl = argv[++i]; continue; }
    if (token === "--llm-lib") { args.llmLib = argv[++i]; continue; }
    if (token === "--format") { args.format = argv[++i]; continue; }
    if (token === "--type") { args.type = argv[++i]; continue; }
    if (token === "--discover-only") { args.discoverOnly = true; continue; }
    throw new Error(`Unknown argument: ${token}`);
  }
  args.out ||= "deals-output.json";
  args.model ||= DEFAULT_MODEL;
  args.format ||= "canonical";
  args.type ||= "deal";
  if (!["auto", ...BUCKETS].includes(args.type)) throw new Error(`Unsupported type: ${args.type}`);
  if (args.format === "startupcredits") args.format = "siterip";
  if (!["canonical", "siterip"].includes(args.format)) throw new Error(`Unsupported format: ${args.format}`);
  args.workers = Number.isFinite(args.workers) && args.workers > 0 ? Math.min(args.workers, 8) : DEFAULT_WORKERS;
  return args;
}

function isUrl(value) {
  return /^https?:\/\//i.test(value);
}

function decodeHtml(value) {
  return value
    .replace(/&nbsp;/g, " ")
    .replace(/&amp;/g, "&")
    .replace(/&quot;/g, '"')
    .replace(/&#39;|&apos;/g, "'")
    .replace(/&lt;/g, "<")
    .replace(/&gt;/g, ">");
}

function htmlToText(html) {
  return decodeHtml(html
    .replace(/<script[\s\S]*?<\/script>/gi, " ")
    .replace(/<style[\s\S]*?<\/style>/gi, " ")
    .replace(/<svg[\s\S]*?<\/svg>/gi, " ")
    .replace(/<noscript[\s\S]*?<\/noscript>/gi, " ")
    .replace(/<[^>]+>/g, " ")
    .replace(/[ \t]+/g, " ")
    .replace(/\n\s*\n+/g, "\n")
    .trim());
}

function extractLinks(text, baseUrl = "") {
  const links = [];
  const patterns = [
    /\[[^\]]*\]\((https?:\/\/[^)\s]+)[^)]*\)/gi,
    /href=["'](https?:\/\/[^"']+)["']/gi,
    /(?<![\w"'=])(https?:\/\/[^\s<>\])}]+)/gi,
  ];
  for (const pattern of patterns) {
    for (const match of text.matchAll(pattern)) links.push(match[1].replace(/[.,;]+$/, ""));
  }
  return [...new Set(links)].filter((url) => !baseUrl || url !== baseUrl);
}

async function fetchSource(url) {
  const response = await fetch(url, { headers: { "user-agent": "SiteripDealProcessor/1.0" } });
  if (!response.ok) throw new Error(`HTTP ${response.status} for ${url}`);
  const html = await response.text();
  return {
    url,
    title: (html.match(/<title[^>]*>([\s\S]*?)<\/title>/i)?.[1] || "").trim(),
    text: htmlToText(html).slice(0, MAX_PAGE_CHARS),
    links: extractLinks(html, url).slice(0, 200),
  };
}

function parseCsv(text) {
  const lines = text.split(/\r?\n/).filter(Boolean);
  if (!lines.length) return [];
  const headers = lines[0].split(",").map((x) => x.trim().toLowerCase());
  return lines.slice(1).map((line) => {
    const values = line.split(",").map((x) => x.trim().replace(/^"|"$/g, ""));
    const row = Object.fromEntries(headers.map((header, index) => [header, values[index] || ""]));
    return { name: row.name || row.title || "Unnamed deal", source_url: row.url || row.source_url || row.link || "", repository_description: row.description || row.summary || "", category_hint: row.category || "" };
  }).filter((row) => isUrl(row.source_url));
}

function parseJson(text) {
  const data = JSON.parse(text);
  const list = Array.isArray(data) ? data : (data.candidates || data.deals || data.items || []);
  return list.map((item) => ({
    name: item.name || item.title || item.provider || "Unnamed deal",
    provider: item.provider || "",
    source_url: item.source_url || item.sourceUrl || item.url || item.link || "",
    repository_description: item.repository_description || item.description || item.summary || "",
    category_hint: item.category_hint || item.category || "",
  })).filter((item) => isUrl(item.source_url));
}

function parseMarkdownCandidates(text) {
  const candidates = [];
  const entryPattern = /(?:^|\n)\s*(?:[-*+]\s+|\d+[.)]\s+)?(?:\*\*([^*]+)\*\*|([^\n:]+?))\s*[:\-]\s*\[?([^\]\s]+https?:\/\/[^\s)]+|https?:\/\/[^\s)]+)[^\n]*\)?([^\n]*)/gi;
  for (const match of text.matchAll(entryPattern)) {
    const name = (match[1] || match[2] || "Unnamed deal").trim();
    const url = (match[3] || "").replace(/[),.;]+$/, "");
    const description = (match[4] || "").replace(/[*_`]/g, "").trim();
    if (isUrl(url)) candidates.push({ name, provider: "", source_url: url, repository_description: description, category_hint: "" });
  }
  if (candidates.length) return candidates;
  return extractLinks(text).map((url) => ({ name: url.split("/")[2] || "Deal", provider: "", source_url: url, repository_description: "", category_hint: "" }));
}

async function loadInput(value, categoryHint = "") {
  if (isUrl(value)) {
    const page = await fetchSource(value);
    return { source: value, sourceText: page.text, sourceLinks: page.links, direct: false, candidates: [{ name: page.title || value, provider: "", source_url: value, repository_description: "", category_hint: categoryHint }] };
  }
  const path = resolve(value);
  const text = await readFile(path, "utf8");
  const extension = extname(path).toLowerCase();
  if (extension === ".json") return { source: path, sourceText: text.slice(0, MAX_SOURCE_CHARS), sourceLinks: extractLinks(text), direct: false, candidates: parseJson(text) };
  if (extension === ".csv") return { source: path, sourceText: text.slice(0, MAX_SOURCE_CHARS), sourceLinks: extractLinks(text), direct: false, candidates: parseCsv(text) };
  const candidates = parseMarkdownCandidates(text);
  return { source: path, sourceText: text.slice(0, MAX_SOURCE_CHARS), sourceLinks: extractLinks(text), direct: false, candidates };
}

function categoryKeyFor(category) {
  const key = String(category || "").trim().toLowerCase();
  return categoryKeys[key] || key.replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "other";
}

function slugify(value) {
  return String(value).toLowerCase().replace(/&/g, "and").replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 80);
}

function validRecord(record) {
  return record && record.name && record.provider && record.sourceUrl && record.details && record.details.length >= 400 && Array.isArray(record.benefits) && Array.isArray(record.restrictions) && Array.isArray(record.placeholders);
}

function toCanonical(record, candidate) {
  return {
    schemaVersion: "1.0.0",
    id: record.slug,
    type: record.type === "offer" ? "offer" : "deal",
    provider: {
      name: record.provider,
      sourceUrl: record.sourceUrl,
    },
    name: record.name,
    headline: record.headline,
    summary: record.description,
    value: {
      raw: record.value,
      label: record.valueLabel,
    },
    classification: {
      category: record.category,
      tags: record.tags,
      stage: record.stage,
      region: record.region,
    },
    terms: {
      duration: record.duration,
      eligibility: record.eligibility,
      benefits: record.benefits,
      restrictions: record.restrictions,
    },
    content: {
      overview: record.overview,
      details: record.details,
    },
    redemption: {
      url: record.applyUrl || record.sourceUrl,
      sourceUrl: record.sourceUrl,
      label: record.applyLabel,
    },
    provenance: {
      discoverySource: candidate.source || candidate.source_url,
      discoveryDescription: record.sourceDescription,
      officialSources: [record.sourceUrl],
      sourceUrls: [candidate.source_url, record.sourceUrl].filter(Boolean).filter((url, index, urls) => urls.indexOf(url) === index),
      thirdParty: record.thirdParty || null,
    },
    review: {
      status: record.reviewStatus || record.status || "review_required",
      confidence: record.confidence || "medium",
      conflicts: record.conflicts,
      placeholders: record.placeholders,
      humanReviewRequired: true,
    },
  };
}

function toPlaybookCanonical(record, candidate) {
  return {
    schemaVersion: "1.0.0",
    id: record.slug,
    bucket: "playbook",
    name: record.name,
    provider: { name: record.provider, sourceUrl: record.sourceUrl },
    type: record.type || "Tool",
    description: record.description,
    installCommand: record.installCommand,
    repoUrl: record.repoUrl,
    tags: record.tags || [],
    sections: record.sections || [],
    provenance: {
      discoverySource: candidate.source || candidate.source_url,
      discoveryDescription: record.sourceDescription || "",
      officialSources: [record.sourceUrl].filter(Boolean),
      sourceUrls: [candidate.source_url, record.sourceUrl].filter(Boolean)
        .filter((u, i, a) => a.indexOf(u) === i),
      thirdParty: record.thirdParty || null,
    },
    review: {
      status: record.reviewStatus || record.status || "review_required",
      confidence: record.confidence || "medium",
      conflicts: record.conflicts || [],
      placeholders: record.placeholders || [],
      humanReviewRequired: true,
    },
  };
}

async function callJson(llm, model, schema, system, user) {
  let lastErr;
  for (let attempt = 0; attempt <= 3; attempt += 1) {
    try {
      const response = await llm.chat({
        model,
        messages: [{ role: "system", content: system }, { role: "user", content: user }],
        max_completion_tokens: 5000,
        reasoning: { effort: "low" },
        response_format: { type: "json_schema", json_schema: { name: schema === discoverySchema ? "deal_discovery" : schema === typeSchema ? "bucket" : schema === playbookSchema ? "playbook" : "normalized_deal", strict: true, schema } },
      });
      const text = response.choices?.[0]?.message?.content;
      if (!text) throw new Error("LLM returned empty structured output");
      return JSON.parse(text);
    } catch (e) {
      // Truncated or malformed structured output is common with long records; retry.
      lastErr = e;
      if (attempt < 3) await new Promise((r) => setTimeout(r, 1200 * (attempt + 1)));
    }
  }
  throw lastErr;
}

async function discoverCandidates(llm, model, loaded) {
  if (loaded.candidates.length > 1 || loaded.candidates[0]?.source_url === loaded.source && loaded.sourceText) {
    const prompt = `Source: ${loaded.source}\n\nSource text:\n${loaded.sourceText.slice(0, MAX_SOURCE_CHARS)}\n\nKnown links:\n${loaded.sourceLinks.join("\n")}\n\nExtract every deal/program candidate represented by this source. Preserve the source's descriptions and URLs, but do not invent missing fields. If this is a direct provider page, return exactly one candidate. Use official provider/product URLs when the source clearly supplies them. Return only structured JSON.`;
    const discovered = await callJson(llm, model, discoverySchema, "You extract deal candidates from lists and provider pages. Never fabricate URLs or terms.", prompt);
    if (discovered.candidates.length) return discovered.candidates;
  }
  return loaded.candidates;
}

async function mapLimit(items, limit, worker) {
  const output = new Array(items.length);
  let cursor = 0;
  async function run() {
    while (true) {
      const index = cursor++;
      if (index >= items.length) return;
      try { output[index] = { index, value: await worker(items[index], index) }; }
      catch (error) { output[index] = { index, error: error.message }; }
    }
  }
  await Promise.all(Array.from({ length: Math.min(limit, items.length || 1) }, run));
  return output;
}

function heuristicBucket(candidate) {
  const hay = `${candidate.source_url} ${candidate.repository_description} ${candidate.name}`.toLowerCase();
  if (/(git clone |npx skills add|github\.com\/[\w.-]+\/[\w.-]+\/?$|open[- ]source|skill pack|workflow pack)/.test(hay)) {
    return { bucket: "playbook", confidence: "high", reason: "repository/skill-pack signals" };
  }
  if (/(custom (credit|offer)|owner[- ]supplied|private offer)/.test(hay)) {
    return { bucket: "offer", confidence: "medium", reason: "owner-supplied offer signals" };
  }
  return null;
}

async function classifyCandidate(llm, model, candidate, sourceContext) {
  const hit = heuristicBucket(candidate);
  if (hit) return hit;
  const prompt = `Candidate:\n${JSON.stringify(candidate, null, 2)}\n\nSource context:\n${(sourceContext || "").slice(0, 8000)}\n\nDecide which bucket this belongs to.\n- deal: a provider-issued credit, discount, promotion or startup program with an external provider page to apply through.\n- offer: a custom credit arrangement supplied by the site owner, not a public provider program.\n- playbook: an open-source GTM system — a skill pack, automation workflow, or standalone tool, usually with a git repository and an install command.\n\nAnswer with exactly one bucket. Do not invent. Return only JSON.`;
  const out = await callJson(llm, model, typeSchema,
    "You classify discovered items into buckets. Accuracy matters more than coverage.", prompt);
  if (!BUCKETS.includes(out.bucket)) throw new Error(`Bad bucket from classifier: ${out.bucket}`);
  return out;
}

async function normalizeCandidate(llm, model, candidate, sourceContext, args, bucket = "deal") {
  const officialUrl = args.officialUrl || candidate.source_url;
  const official = await fetchSource(officialUrl);
  const schema = bucket === "playbook" ? playbookSchema : dealSchema;
  const system = bucket === "playbook"
    ? "You are a careful open-source software cataloguer. Accuracy and traceability matter more than persuasive copy."
    : "You are a careful deal researcher and normalization editor. Accuracy and traceability are more important than persuasive copy.";
  const shape = bucket === "playbook"
    ? `Produce one normalized Playbook record: an open-source GTM system. Fill name, provider (the publishing org), type (Skill Pack | Workflow | Tool), description, installCommand (verbatim, e.g. "git clone ..." or "npx skills add ..."), repoUrl, tags, sections (each {title, body} from the page's own headings), sourceUrl. Do not invent commands or repositories — copy them from the page. Set status and reviewStatus to review_required unless the evidence is unusually complete.`
    : `Produce one normalized ${BUCKET_LABEL[bucket]} record. The official page is the source of truth. Treat the catalog description only as discovery input. Do not invent value, duration, eligibility, benefits, restrictions, region, stage, or an application URL. Use exactly "Not specified" when the official material does not confirm a fact and add a clear placeholder. If the official URL is redirected, repurposed, missing, or conflicts with the catalog, preserve the catalog name but use the current official provider/page facts and record the conflict.\n\nThe details field must be 130-190 words, roughly 800-1,200 characters, and explain what the offer is, who it may fit, the main value, important conditions, and how to redeem it. Set status and reviewStatus to review_required unless the supplied evidence is unusually complete and current.`;
  const prompt = `Bucket: ${BUCKET_LABEL[bucket]}\nCandidate from source catalog:\n${JSON.stringify(candidate, null, 2)}\n\nCatalog/source context:\n${sourceContext.slice(0, 18000)}\n\nOfficial provider URL fetched:\n${officialUrl}\nOfficial page title:\n${official.title}\nOfficial page text:\n${official.text}\n\nOfficial page links:\n${official.links.slice(0, 80).join("\n")}\n\n${shape} Return only JSON matching the schema.`;
  const record = await callJson(llm, model, schema, system, prompt);
  record.kind = bucket;
  record.slug = slugify(record.slug || record.name);
  record.sourceUrl = record.sourceUrl || candidate.source_url || officialUrl;
  record.thirdParty = assessThirdParty({
    provider: record.provider, url: record.sourceUrl, links: official.links,
  });
  if (bucket === "playbook") {
    record.status = record.status || "review_required";
    record.reviewStatus = record.reviewStatus || record.status;
    if (!record.installCommand) throw new Error(`Quality gate failed for ${candidate.name || candidate.source_url}: no install command`);
    return record;
  }
  record.categoryKey = record.categoryKey || categoryKeyFor(record.category);
  record.applyUrl = record.applyUrl || record.sourceUrl;
  record.featured = Boolean(record.featured);
  record.tone = record.tone || "cloud";
  if (!validRecord(record)) throw new Error(`Quality gate failed for ${candidate.name || candidate.source_url}`);
  return record;
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  if (args.help) { usage(); return; }
  if (!args.inputs.length) throw new Error("At least one --input is required. Use --help for examples.");
  if (args.officialUrl && args.inputs.length !== 1) throw new Error("--official-url can only be used with one input.");
  const loaded = [];
  for (const input of args.inputs) {
    if (!input) continue;
    if (!isUrl(input) && !existsSync(resolve(input))) throw new Error(`Input does not exist: ${input}`);
    loaded.push(await loadInput(input, args.category));
  }

  const allCandidates = [];
  for (const item of loaded) {
    if (args.dryRun) {
      allCandidates.push(...item.candidates);
      continue;
    }
    const llmPath = args.llmLib || DEFAULT_LLM_LIB;
  if (!existsSync(resolve(llmPath))) throw new Error(`LLM library not found at ${llmPath}. Pass --llm-lib <path> (or set SITERIP_LLM_LIB). --dry-run needs no LLM.`);
  const { LlmClient } = await import(pathToFileURL(llmPath).href);
    if (!globalThis.__dealProcessorLLM) globalThis.__dealProcessorLLM = new LlmClient({ timeoutMs: 300000, maxRetries: 3 });
    const discovered = await discoverCandidates(globalThis.__dealProcessorLLM, args.model, item);
    allCandidates.push(...discovered.map((candidate) => ({ ...candidate, source: item.source, sourceText: item.sourceText })));
  }

  const deduped = [...new Map(allCandidates.filter((candidate) => isUrl(candidate.source_url)).map((candidate) => [candidate.source_url, candidate])).values()];
  const candidates = Number.isFinite(args.limit) ? deduped.slice(0, args.limit) : deduped;
  if (args.dryRun) {
    const result = { schemaVersion: "1.0.0", run: { processor: "agnostic-deal-processor", dryRun: true, inputs: args.inputs, candidateCount: candidates.length }, candidates };
    await writeFile(args.out, JSON.stringify(result, null, 2) + "\n");
    console.log(`Wrote ${candidates.length} parsed candidates to ${args.out}`);
    return;
  }

  const llmPath = args.llmLib || DEFAULT_LLM_LIB;
  if (!existsSync(resolve(llmPath))) throw new Error(`LLM library not found at ${llmPath}. Pass --llm-lib <path> (or set SITERIP_LLM_LIB). --dry-run needs no LLM.`);
  const { LlmClient } = await import(pathToFileURL(llmPath).href);
  const llm = globalThis.__dealProcessorLLM || new LlmClient({ timeoutMs: 300000, maxRetries: 3 });
  // Parse only: show what discovery pulls out of the source, no normalization.
  if (args.discoverOnly) {
    const out = { run: { processor: "siterip-source-probe", inputs: args.inputs, limit: args.limit ?? null }, candidateCount: candidates.length, candidates };
    await writeFile(args.out, JSON.stringify(out, null, 2) + "\n");
    console.log(`Discovered ${candidates.length} candidate(s) from ${args.inputs.length} source(s) -> ${args.out}`);
    return;
  }

  // Segment: classify every candidate into a bucket before normalizing.
  const classified = await mapLimit(candidates, args.workers, async (candidate) => {
    if (args.type !== "auto") return { bucket: args.type, confidence: "forced", reason: "--type" };
    try {
      return await classifyCandidate(llm, args.model, candidate, candidate.sourceText || "");
    } catch (e) {
      return { bucket: "deal", confidence: "low", reason: `classification failed: ${e.message}` };
    }
  });
  const bucketOf = (index) => classified[index]?.value?.bucket || "deal";

  const results = await mapLimit(candidates, args.workers, (candidate, index) =>
    normalizeCandidate(llm, args.model, candidate, candidate.sourceText || "", args, bucketOf(index)));
  const successful = results.filter((result) => result.value).map((result) => ({ record: result.value, candidate: candidates[result.index] }));
  const records = successful.map((item) => item.record);
  const failures = results.filter((result) => result.error).map((result) => ({ candidate: candidates[result.index], error: result.error }));
  const buckets = { deal: [], offer: [], playbook: [] };
  for (const item of successful) buckets[item.record.kind || "deal"]?.push(item);
  const output = args.type === "auto"
    ? {
        schemaVersion: "1.0.0",
        run: {
          processor: "siterip-segmented-processor",
          model: args.model,
          inputs: args.inputs,
          candidateCount: candidates.length,
          counts: {
            deals: buckets.deal.length,
            offers: buckets.offer.length,
            playbooks: buckets.playbook.length,
          },
          failureCount: failures.length,
          generatedAt: new Date().toISOString(),
          humanReviewRequired: true,
        },
        buckets: {
          deals: buckets.deal.map((item) => toCanonical({ ...item.record, type: "deal" }, item.candidate)),
          offers: buckets.offer.map((item) => toCanonical({ ...item.record, type: "offer" }, item.candidate)),
          playbooks: buckets.playbook.map((item) => toPlaybookCanonical(item.record, item.candidate)),
        },
        errors: failures.map((failure) => ({ source: failure.candidate?.source_url || "unknown", message: failure.error })),
      }
    : args.format === "siterip"
    ? {
        meta: {
          processor: "siterip-deal-processor",
          version: "1.0.0",
          model: args.model,
          inputs: args.inputs,
          candidateCount: candidates.length,
          recordCount: records.length,
          failureCount: failures.length,
          generatedAt: new Date().toISOString(),
          humanReviewRequired: true,
        },
        records,
        failures,
      }
    : {
        schemaVersion: "1.0.0",
        run: {
          processor: "agnostic-deal-processor",
          model: args.model,
          inputs: args.inputs,
          candidateCount: candidates.length,
          itemCount: records.length,
          failureCount: failures.length,
          generatedAt: new Date().toISOString(),
          humanReviewRequired: true,
        },
        items: successful.map((item) => toCanonical(item.record, item.candidate)),
        errors: failures.map((failure) => ({ source: failure.candidate?.source_url || "unknown", message: failure.error })),
      };
  await writeFile(args.out, JSON.stringify(output, null, 2) + "\n");
  if (args.type === "auto") {
    const c = output.run.counts;
    console.log(`Segmented ${c.deals} deal(s), ${c.offers} offer(s), ${c.playbooks} playbook(s); ${failures.length} failure(s) -> ${args.out}`);
  } else {
    console.log(`Wrote ${records.length} normalized records and ${failures.length} failures to ${args.out}`);
  }
}

main().catch((error) => { console.error(`deal-processor: ${error.message}`); process.exitCode = 1; });
