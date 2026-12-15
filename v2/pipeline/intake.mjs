#!/usr/bin/env node
/**
 * Siterip intake — register a source plus a human note on how to process it,
 * and decide whether that work is one-time or recurring (and how often).
 *
 *   node pipeline/intake.mjs --source <url-or-file> --note "<how to process it>"
 *   node pipeline/intake.mjs --list
 *
 * Appends to v2/config/intake.json. Nothing here executes the work; it turns
 * an ad-hoc instruction into a scheduled, reviewable item.
 */

import { readFileSync, writeFileSync, existsSync, mkdirSync, statSync } from "node:fs";
import { resolve, dirname, extname } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const V2 = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const CONFIG = resolve(V2, "config");
const STORE = resolve(CONFIG, "intake.json");
const DEFAULT_LLM_LIB = resolve(V2, "pipeline", "lib", "llm-openai-compat.mjs");

const CADENCES = ["3x_daily", "daily", "weekly", "monthly"];
const schema = {
  type: "object",
  additionalProperties: false,
  properties: {
    mode: { type: "string", enum: ["once", "recurring"] },
    cadence: { type: "string", enum: [...CADENCES, "none"] },
    cadenceNote: { type: "string" },
    instruction: { type: "string" },
    confidence: { type: "string", enum: ["high", "medium", "low"] },
    reason: { type: "string" },
  },
  required: ["mode", "cadence", "cadenceNote", "instruction", "confidence", "reason"],
};

function usage() {
  console.log(`Siterip intake

Usage:
  node pipeline/intake.mjs --source <url-or-file> --note "<how to process it>"
  node pipeline/intake.mjs --list

Options:
  --source <value>   URL or local file to pull from
  --note <text>      The instruction: what to extract and how
  --out <file>       Defaults to config/intake.json
  --third-party      Declare the source as a third-party listing, not the vendor's own page
  --llm-lib <path>   OpenAI-compatible adapter
  --model <id>       Defaults to gpt-6-luna
  --list             Show registered items`);
}

function parseArgs(argv) {
  const args = { llmLib: DEFAULT_LLM_LIB, model: "gpt-6-luna" };
  for (let i = 0; i < argv.length; i += 1) {
    const token = argv[i];
    if (token === "--help") { args.help = true; continue; }
    if (token === "--list") { args.list = true; continue; }
    if (token === "--source") { args.source = argv[++i]; continue; }
    if (token === "--note") { args.note = argv[++i]; continue; }
    if (token === "--out") { args.out = argv[++i]; continue; }
    if (token === "--third-party") { args.thirdParty = true; continue; }
    if (token === "--llm-lib") { args.llmLib = argv[++i]; continue; }
    if (token === "--model") { args.model = argv[++i]; continue; }
    throw new Error(`Unknown argument: ${token}`);
  }
  args.out ||= STORE;
  return args;
}

/** Light probe: is the source reachable, and what is it? */
async function probe(source) {
  if (/^https?:\/\//i.test(source)) {
    try {
      const r = await fetch(source, { headers: { "user-agent": "SiteripIntake/1.0" } });
      const body = await r.text();
      const title = (body.match(/<title[^>]*>([\s\S]*?)<\/title>/i)?.[1] || "").trim().slice(0, 120);
      return { kind: "site", reachable: r.ok, httpStatus: r.status, title, bytes: body.length };
    } catch (e) {
      return { kind: "site", reachable: false, error: e.message };
    }
  }
  const p = resolve(source);
  if (!existsSync(p)) return { kind: "file", reachable: false, error: "not found" };
  const st = statSync(p);
  const text = readFileSync(p, "utf8").slice(0, 400);
  return { kind: "file", reachable: true, bytes: st.size, ext: extname(p), preview: text.replace(/\s+/g, " ").slice(0, 160) };
}

async function classify(llm, model, source, note, probed) {
  const prompt = `A human registered this source and wrote an instruction for handling it.

Source: ${source} (${probed.kind}, reachable: ${probed.reached ?? probed.reachable})
Instruction: "${note}"

Decide:
- mode: "once" if this is a single extraction that will not change (a fixed list, a one-off page, a file).
        "recurring" if the source is expected to change and should be re-read.
- cadence: how often to re-read it — one of ${CADENCES.join(", ")}, or "none" when mode is "once".
- instruction: rewrite the human's note into one imperative sentence an operator can execute.
- confidence and reason.

Do not invent facts about the source beyond what the probe shows. Return only JSON.`;

  let lastErr;
  for (let attempt = 0; attempt <= 2; attempt += 1) {
    try {
      const response = await llm.chat({
        model,
        messages: [
          { role: "system", content: "You triage source registrations into scheduled work items." },
          { role: "user", content: prompt },
        ],
        max_completion_tokens: 2000,
        reasoning: { effort: "low" },
        response_format: { type: "json_schema", json_schema: { name: "intake", strict: true, schema } },
      });
      const text = response.choices?.[0]?.message?.content;
      if (!text) throw new Error("LLM returned empty content");
      return JSON.parse(text);
    } catch (e) {
      lastErr = e;
      if (attempt < 2) await new Promise((r) => setTimeout(r, 1000 * (attempt + 1)));
    }
  }
  throw lastErr;
}

function loadItems(path) {
  try { return JSON.parse(readFileSync(path, "utf8")).items || []; } catch { return []; }
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  if (args.help) { usage(); return; }

  if (args.list) {
    const items = loadItems(args.out);
    if (!items.length) { console.log("No sources registered."); return; }
    for (const it of items) {
      console.log(`${it.mode === "once" ? "one-time " : `recurring `} ${it.cadence.padEnd(9)} ${it.source}`);
      console.log(`           note: ${it.note}`);
      console.log(`           do:   ${it.instruction}`);
    }
    return;
  }

  if (!args.source || !args.note) throw new Error("--source and --note are both required.");

  const probed = await probe(args.source);
  if (!probed.reachable) throw new Error(`Source not reachable: ${args.source} (${probed.error || probed.httpStatus || "unknown"})`);

  const { LlmClient } = await import(pathToFileURL(resolve(args.llmLib)).href);
  const llm = new LlmClient({ timeoutMs: 120000, maxRetries: 2 });
  const decision = await classify(llm, args.model, args.source, args.note, probed);

  const item = {
    id: `src_${Date.now().toString(36)}`,
    source: args.source,
    kind: probed.kind,
    note: args.note,
    mode: decision.mode,
    cadence: decision.mode === "recurring" ? decision.cadence : "none",
    cadenceNote: decision.cadenceNote,
    instruction: decision.instruction,
    confidence: decision.confidence,
    reason: decision.reason,
    capturedAt: new Date().toISOString(),
    thirdParty: Boolean(args.thirdParty),
    lastRun: null,
    runs: 0,
  };

  const items = loadItems(args.out).filter((it) => it.source !== item.source);
  items.push(item);
  mkdirSync(dirname(args.out), { recursive: true });
  writeFileSync(args.out, JSON.stringify({ items }, null, 2) + "\n");

  console.log(`${decision.mode === "once" ? "ONE-TIME" : "RECURRING"} · cadence ${item.cadence}${decision.confidence ? ` · confidence ${decision.confidence}` : ""}`);
  console.log(`  source: ${item.source} (${probed.kind}, ${probed.bytes} bytes)`);
  console.log(`  note:   ${item.note}`);
  console.log(`  do:     ${item.instruction}`);
  console.log(`  why:    ${item.reason}`);
  console.log(`  saved:  ${args.out} [${items.length} item(s)]`);
}

main().catch((e) => { console.error(`intake: ${e.message}`); process.exitCode = 1; });
