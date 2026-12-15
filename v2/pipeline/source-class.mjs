#!/usr/bin/env node
/**
 * Source class — is this URL the vendor's own page, or a third-party listing?
 *
 * Two ways to know:
 *   1. inferred now, from structure — a directory page links out to many
 *      unrelated domains; a vendor's program page links mostly to itself. The
 *      processor already holds those links, so this costs nothing.
 *   2. learned earlier — a reviewer's rejection note naming a third-party site
 *      is recorded here and wins over inference on every later run.
 *
 * Nothing here decides anything. It produces a suspicion the human confirms.
 */

import { readFileSync, writeFileSync, existsSync, mkdirSync } from "node:fs";
import { resolve, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const V2 = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const STORE = resolve(V2, "state", "source-classes.json");

/** How many unrelated outbound domains make a page look like a directory. */
export const DIRECTORY_THRESHOLD = 40;

const RE_THIRD_PARTY = /(third[\s_-]?party|aggregat|directory|listing| Roundup|curated|not the (official|vendor|provider)|reseller|mirror)/i;
const RE_FIRST_PARTY = /(official (site|page)|vendor'?s own|first[\s_-]?party)/i;

export function loadClasses() {
  try {
    const d = JSON.parse(readFileSync(STORE, "utf8"));
    return d.classes || {};
  } catch { return {}; }
}

export function saveClasses(classes) {
  mkdirSync(dirname(STORE), { recursive: true });
  writeFileSync(STORE, JSON.stringify({ classes }, null, 2) + "\n");
}

/** Record what a human said about a host. Evidence is kept verbatim. */
export function learn(host, kind, evidence) {
  if (!host) return null;
  const classes = loadClasses();
  classes[host] = { kind, evidence: String(evidence || "").slice(0, 400), decidedAt: new Date().toISOString() };
  saveClasses(classes);
  return classes[host];
}

/** True when a rejection/rewrite comment reads like "this is a third-party site". */
export function noteSuggestsThirdParty(comment) {
  return RE_THIRD_PARTY.test(String(comment || "")) && !RE_FIRST_PARTY.test(String(comment || ""));
}

function domainOf(url) {
  try { return new URL(String(url)).hostname.replace(/^www\./, "").toLowerCase(); } catch { return ""; }
}

/**
 * @returns {{kind:'first_party'|'third_party'|'unknown', strength:'strong'|'medium'|'weak'|'learned'|'none', reason:string, host:string, outbound:number}}
 */
export function assessThirdParty({ provider = "", url = "", links = [] }) {
  const host = domainOf(url);
  if (!host) return { kind: "unknown", strength: "none", reason: "no url to inspect", host: "" };

  const learned = loadClasses()[host];
  if (learned) {
    return { kind: learned.kind, strength: "learned", reason: `reviewer note: ${learned.evidence}`, host, outbound: null };
  }

  const tokens = String(provider).toLowerCase().replace(/[^a-z0-9]+/g, " ").split(" ")
    .filter((t) => t.length > 2);
  const matched = tokens.filter((t) => host.includes(t));

  const outbound = new Set();
  for (const l of links) {
    const d = domainOf(l);
    if (d && d !== host) outbound.add(d);
  }

  // Brand in the domain is the reliable signal. Big vendor pages still link out
  // to legal/social/CDN, so the directory test needs a high bar.
  if (matched.length) {
    return {
      kind: "first_party", strength: "medium", host, outbound: outbound.size,
      reason: `provider name appears in ${host}`,
    };
  }
  if (outbound.size >= DIRECTORY_THRESHOLD) {
    return {
      kind: "third_party", strength: "strong", host, outbound: outbound.size,
      reason: `${outbound.size} unrelated outbound domains — looks like a directory`,
    };
  }
  return {
    kind: "third_party", strength: "weak", host, outbound: outbound.size,
    reason: `"${provider}" appears nowhere in ${host} — confirm or reject`,
  };
}

export function classifyUrl(url) {
  const host = domainOf(url);
  const learned = loadClasses()[host];
  return learned ? { host, ...learned } : { host, kind: null, evidence: null };
}

const isMain = process.argv[1] && resolve(process.argv[1]) === resolve(fileURLToPath(import.meta.url));
if (isMain) {
  const classes = loadClasses();
  console.log(`${Object.keys(classes).length} learned source class(es)`);
  for (const [host, c] of Object.entries(classes)) console.log(`  ${c.kind.padEnd(12)} ${host} — ${c.evidence}`);
}
