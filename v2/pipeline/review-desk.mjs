#!/usr/bin/env node
/**
 * Siterip review desk — the approval surface for staged blocks.
 *
 * The staged site is static, so a click there cannot persist a decision. This
 * desk is the write side: it lists pending blocks by batch, records
 * Accept / Reject / Rewrite (+ comment) into the block's state file on the
 * `staging` branch, and can promote approved blocks to `main`.
 *
 * Local only (127.0.0.1). No auth — do not expose this port.
 *
 *   node pipeline/review-desk.mjs [--port 8083]
 */

import { createServer } from "node:http";
import { readFileSync, writeFileSync, existsSync, mkdirSync, readdirSync, rmSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { resolve, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { learn, classifyUrl, loadClasses } from "./source-class.mjs";
import { interpretNote } from "./note-intent.mjs";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..", "..");   // repo root
const V2 = resolve(ROOT, "v2");
const STAGING = resolve(V2, "asset content", "staging");
const QUEUE = resolve(V2, "rewrite-queue");
const STAGED_SITE = process.env.SITERIP_STAGED_SITE || "http://127.0.0.1:8082";
const BUCKETS = { deals: "deals", offers: "offers", playbooks: "playbooks" };
const PORT = Number(process.argv.includes("--port") ? process.argv[process.argv.indexOf("--port") + 1] : 8083);

// ------------------------------------------------------------------ git ----
function git(args, opts = {}) {
  return execFileSync("git", args, { cwd: ROOT, encoding: "utf8", ...opts });
}

function currentBranch() {
  return git(["rev-parse", "--abbrev-ref", "HEAD"]).trim();
}

/**
 * Commit working-tree changes to `branch` and push — without moving HEAD.
 * Uses a throwaway index so the checkout is never touched.
 */
function commitToBranch(branch, message, paths) {
  const tmpIndex = resolve(ROOT, ".git", `index-desk-${process.pid}`);
  const env = { ...process.env, GIT_INDEX_FILE: tmpIndex };
  try {
    execFileSync("git", ["read-tree", branch], { cwd: ROOT, env, encoding: "utf8", timeout: 60000 });
    const present = paths.filter((p) => existsSync(resolve(ROOT, p)));
    if (present.length) {
      execFileSync("git", ["add", "-A", "--", ...present], { cwd: ROOT, env, encoding: "utf8", timeout: 60000 });
    }
    let tree;
    try {
      tree = execFileSync("git", ["write-tree"], { cwd: ROOT, env, encoding: "utf8", timeout: 60000 }).trim();
    } catch {
      return false; // nothing to commit
    }
    const parent = execFileSync("git", ["rev-parse", branch], { cwd: ROOT, encoding: "utf8", timeout: 60000 }).trim();
    const parentTree = execFileSync("git", ["rev-parse", `${branch}^{tree}`], { cwd: ROOT, encoding: "utf8", timeout: 60000 }).trim();
    if (tree === parentTree) return false; // no change
    const commit = execFileSync("git",
      ["-c", "user.name=j4pras-gtm", "-c", "user.email=j4pras@gmail.com",
       "commit-tree", tree, "-p", parent, "-m", message],
      { cwd: ROOT, env, encoding: "utf8", timeout: 60000 }).trim();
    execFileSync("git", ["update-ref", `refs/heads/${branch}`, commit],
      { cwd: ROOT, encoding: "utf8", timeout: 60000 });
    execFileSync("git", ["push", "--quiet", "origin", branch],
      { cwd: ROOT, encoding: "utf8", timeout: 120000 });
    return true;
  } finally {
    rmSync(tmpIndex, { force: true });
  }
}

const STAGED_PATHS = ["v2/asset content/staging", "v2/rewrite-queue"];
const MAIN_PATHS = [
  "v2/asset content/deals", "v2/asset content/offers", "v2/asset content/playbooks",
  "v2/asset content/deals.json", "v2/asset content/offers.json", "v2/asset content/playbooks.json",
];

// ----------------------------------------------------------------- data ----
function readJson(p, fallback = null) {
  try { return JSON.parse(readFileSync(p, "utf8")); } catch { return fallback; }
}

function writeJson(p, obj) {
  mkdirSync(dirname(p), { recursive: true });
  writeFileSync(p, JSON.stringify(obj, null, 2) + "\n");
}

function loadBlocks() {
  const out = [];
  if (!existsSync(STAGING)) return out;
  for (const bucket of Object.keys(BUCKETS)) {
    const dir = resolve(STAGING, bucket);
    if (!existsSync(dir)) continue;
    for (const f of readdirSync(dir).filter((f) => f.endsWith(".json") && !f.endsWith(".state.json")).sort()) {
      const slug = f.replace(/\.json$/, "");
      const record = readJson(resolve(dir, f), {});
      const state = readJson(resolve(dir, `${slug}.state.json`), {});
      out.push({
        slug, bucket, dir,
        name: record.name || record.title || slug,
        type: record.type || record.category || "",
        state: state.state || "pending",
        iteration: Number(state.iteration) || 1,
        batch: state.batch || "",
        note: state.note || "",
        contentHash: state.contentHash || "",
        updatedAt: state.updatedAt || "",
      });
    }
  }
  return out;
}

function loadQueue() {
  if (!existsSync(QUEUE)) return [];
  return readdirSync(QUEUE, { withFileTypes: true })
    .filter((d) => d.isDirectory())
    .flatMap((d) => readdirSync(resolve(QUEUE, d.name))
      .filter((f) => f.endsWith(".json"))
      .map((f) => ({ bucket: d.name, ...readJson(resolve(QUEUE, d.name, f), {}) })));
}

// -------------------------------------------------------------- actions ----
function decide({ slug, bucket, decision, comment }) {
  const dir = resolve(STAGING, bucket);
  const statePath = resolve(dir, `${slug}.state.json`);
  const state = readJson(statePath, {});
  const now = new Date().toISOString();

  if (!["accept", "reject", "rewrite"].includes(decision)) throw new Error(`bad decision: ${decision}`);
  if (decision === "rewrite" && !String(comment || "").trim()) {
    throw new Error("a rewrite needs a comment — it becomes the enrichment instruction");
  }

  // One interpretation feeds both the stored instruction and the source
  // classifier, so a comment cannot mean two different things.
  const intent = interpretNote(comment);
  const instruction = intent.instruction;

  const next = {
    ...state,
    slug,
    state: decision === "accept" ? "approved" : decision === "reject" ? "rejected" : "rewrite",
    note: decision === "rewrite" ? instruction : (state.note || ""),
    decidedAt: now,
    updatedAt: now,
  };

  writeJson(statePath, next);
  if (decision === "rewrite") {
    writeJson(resolve(QUEUE, bucket, `${slug}.json`), {
      slug, bucket, iteration: Number(state.iteration) || 1,
      instruction, comment: instruction, batch: state.batch || "",
      requestedAt: now,
    });
  }
  let learned = null;
  if (decision !== "accept" && intent.thirdParty && !intent.thirdParty.ambiguous) {
    const rec = readJson(resolve(STAGING, bucket, `${slug}.json`), {});
    const { host } = classifyUrl(rec.sourceUrl || rec.repoUrl || "");
    if (host) learned = learn(host, "third_party", instruction);
  }
  const msg = decision === "accept" ? `Review: accept ${slug}`
    : decision === "reject" ? `Review: reject ${slug}`
      : `Review: rewrite ${slug} (comment recorded)`;
  const committed = commitToBranch("staging", msg, STAGED_PATHS);
  return {
    committed,
    learned,
    ambiguous: intent.thirdParty && intent.thirdParty.ambiguous ? intent.thirdParty : null,
  };
}

function promote() {
  const blocks = loadBlocks().filter((b) => b.state === "approved");
  if (!blocks.length) return { promoted: 0 };
  const promoted = [];

  // staging: mark promoted
  for (const b of blocks) {
    const p = resolve(STAGING, b.bucket, `${b.slug}.state.json`);
    writeJson(p, { ...readJson(p, {}), state: "promoted", promotedAt: new Date().toISOString() });
  }
  commitToBranch("staging", `Review: mark ${blocks.length} block(s) promoted`, STAGED_PATHS);

  // main: copy the approved records into the production buckets
  for (const b of blocks) {
    const src = readJson(resolve(STAGING, b.bucket, `${b.slug}.json`), null);
    if (!src) continue;
    const dest = resolve(V2, "asset content", BUCKETS[b.bucket], `${b.slug}.json`);
    writeJson(dest, src);
    const idx = resolve(V2, "asset content", `${BUCKETS[b.bucket]}.json`);
    const rows = Array.isArray(readJson(idx, [])) ? readJson(idx, []) : [];
    const { state: _s, staged: _st, kind: _k, ...row } = src;
    writeJson(idx, [...rows.filter((r) => r.slug !== b.slug), row]);
    promoted.push(b.slug);
  }
  if (promoted.length) {
    commitToBranch("main", `Promote ${promoted.length} block(s) to production`, MAIN_PATHS);
  }
  return { promoted: promoted.length };
}

function rebuildStaged() {
  try {
    execFileSync("python3", ["chassis/build.py", "--staging"], { cwd: V2, stdio: "ignore" });
    return true;
  } catch { return false; }
}

// ------------------------------------------------------------------ html ---
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const STATE_LABEL = { pending: "Awaiting review", approved: "Accepted", rejected: "Rejected", rewrite: "Rewrite requested", promoted: "Promoted", stale: "Stale" };

function loadFlags() {
  const data = readJson(resolve(V2, "state", "anomalies.json"), null);
  const out = {};
  for (const f of data?.flags || []) {
    for (const slug of f.slugs || []) (out[slug] ||= []).push(f);
  }
  return out;
}

function flagList(rows) {
  if (!rows || !rows.length) return "";
  return `<ul class="flags">${rows.map((f) =>
    `<li><span class="flag ${esc(f.severity)}">${esc(f.severity)}</span>${esc(f.detail)}</li>`).join("")}</ul>`;
}

function page({ blocks, queue, message }) {
  const flags = loadFlags();
  const byBatch = {};
  for (const b of blocks) (byBatch[b.batch || "unbatched"] ||= []).push(b);
  const batchHtml = Object.keys(byBatch).sort().reverse().map((batch) => {
    const rows = byBatch[batch].map((b) => `
      <div class="block" data-state="${esc(b.state)}">
        <div class="block-head">
          <div>
            <span class="badge badge-${esc(b.state)}">${esc(STATE_LABEL[b.state] || b.state)}</span>
            <span class="meta">${esc(b.bucket)} · iteration ${b.iteration}${b.updatedAt ? " · " + esc(b.updatedAt.slice(0, 10)) : ""}</span>
          </div>
          <a class="link" href="${esc(STAGED_SITE)}/${esc(b.bucket)}/${esc(b.slug)}/" target="_blank" rel="noopener">open details ↗</a>
        </div>
        <h3>${esc(b.name)}</h3>
        ${b.note ? `<p class="note"><b>Rewrite request:</b> ${esc(b.note)}</p>` : ""}
        ${flagList(flags[b.slug])}
        <form class="actions" method="post" action="/decide">
          <input type="hidden" name="slug" value="${esc(b.slug)}">
          <input type="hidden" name="bucket" value="${esc(b.bucket)}">
          <button class="btn accept" name="decision" value="accept">Accept</button>
          <button class="btn reject" name="decision" value="reject">Reject</button>
          <span class="rewrite">
            <input type="text" name="comment" placeholder="rewrite instruction" size="34">
            <button class="btn rewrite" name="decision" value="rewrite">Rewrite</button>
          </span>
        </form>
      </div>`).join("");
    return `<section class="batch"><h2>${esc(batch)} <span class="count">${byBatch[batch].length}</span></h2>${rows}</section>`;
  }).join("");

  const queueHtml = queue.length ? `<section class="batch"><h2>Rewrite queue <span class="count">${queue.length}</span></h2>${queue.map((q) => `
      <div class="block" data-state="rewrite">
        <h3>${esc(q.slug)} <span class="meta">${esc(q.bucket)} · iteration ${q.iteration}</span></h3>
        <p class="note">${esc(q.comment)}</p>
      </div>`).join("")}</section>` : "";

  return `<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Siterip review desk</title>
<style>
  body{margin:0;background:#0f0f10;color:#e9e9ec;font:14px/1.5 ui-monospace,SFMono-Regular,Menlo,monospace;padding:28px}
  a{color:#2BDFDC}
  h1{font-size:20px;margin:0 0 4px}
  h2{font-size:13px;text-transform:uppercase;letter-spacing:.12em;color:#8b8b93;margin:26px 0 12px}
  h3{font-size:15px;margin:0 0 6px;color:#fff}
  .sub{color:#8b8b93;font-size:12px;margin-bottom:18px}
  .batch{border-top:1px solid #26262b;padding-top:6px}
  .count{color:#6b6b74;font-weight:400}
  .block{border:1px solid #26262b;border-radius:10px;padding:14px 16px;margin:10px 0;background:#151517}
  .block[data-state="approved"]{border-color:#1f6f6b}
  .block[data-state="rejected"]{border-color:#5a2222;opacity:.75}
  .block[data-state="promoted"]{border-color:#2a4a2f;opacity:.7}
  .block-head{display:flex;justify-content:space-between;align-items:center;gap:12px}
  .badge{font-size:10px;letter-spacing:.1em;text-transform:uppercase;padding:4px 9px;border-radius:999px;background:#2a2a30;color:#cfcfd6}
  .badge-pending{background:#2a2a30}.badge-approved{background:#0EA5A4;color:#04100f}
  .badge-rejected{background:#7a2b2b}.badge-rewrite{background:#7a5a1e}.badge-promoted{background:#2a4a2f}
  .meta{color:#8b8b93;font-size:11px;margin-left:8px}
  .link{font-size:12px;white-space:nowrap}
  .note{color:#c9a86a;font-size:12px;margin:6px 0}
  .flags{list-style:none;margin:6px 0;padding:0;display:grid;gap:4px}
  .flags li{font-size:11.5px;color:#c9b48a;line-height:1.45}
  .flag{font-size:9px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;
        padding:2px 7px;border-radius:999px;margin-right:7px;background:#7a5a1e;color:#fff}
  .flag-info{background:#3a3a42;color:#cfcfd6}
  .actions{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-top:10px}
  .btn{font:inherit;font-size:12px;font-weight:600;padding:7px 14px;border-radius:6px;border:1px solid #3a3a42;background:transparent;color:#dcdce2;cursor:pointer}
  .btn:hover{border-color:#fff;color:#fff}
  .accept{background:#2BDFDC;border-color:#2BDFDC;color:#04100f}
  .accept:hover{background:#0EA5A4;border-color:#0EA5A4;color:#04100f}
  .reject:hover{border-color:#c66;color:#c66}
  .rewrite{display:inline-flex;gap:6px;align-items:center}
  input[type=text]{font:inherit;font-size:12px;padding:7px 10px;border-radius:6px;border:1px solid #3a3a42;background:#0f0f10;color:#e9e9ec;width:280px}
  .msg{border:1px solid #1f6f6b;background:#0f2a29;color:#8fe3e0;padding:10px 14px;border-radius:8px;font-size:12px;margin-bottom:14px}
  .msg.err{border-color:#5a2222;background:#2a1212;color:#e0a0a0}
  .bar{display:flex;gap:10px;align-items:center;margin:14px 0 0}
  .bar form{display:inline}
</style></head><body>
<h1>Siterip review desk</h1>
<p class="sub">Staged blocks only · decisions are written to the <code>staging</code> branch · <a href="/queue">rewrite queue</a></p>
${message ? `<div class="msg ${message.error ? "err" : ""}">${esc(message.text)}</div>` : ""}
<div class="bar">
  <form method="post" action="/promote"><button class="btn accept">Promote approved to production</button></form>
  <span class="meta">approved blocks are copied into <code>asset content/</code> on <code>main</code></span>
</div>
${blocks.length ? batchHtml : '<p class="sub">No staged blocks.</p>'}
${queueHtml}
</body></html>`;
}

function queuePage(queue) {
  return `<!doctype html><html><head><meta charset="utf-8"><title>rewrite queue</title>
<style>body{margin:0;background:#0f0f10;color:#e9e9ec;font:14px/1.5 ui-monospace,Menlo,monospace;padding:28px}
table{width:100%;border-collapse:collapse}td,th{text-align:left;padding:9px 10px;border-bottom:1px solid #26262b;font-size:12px}
th{color:#8b8b93;text-transform:uppercase;font-size:10px;letter-spacing:.1em}a{color:#2BDFDC}</style></head><body>
<h1>Rewrite queue</h1><p class="sub"><a href="/">← back to desk</a></p>
${queue.length ? `<table><thead><tr><th>Block</th><th>Bucket</th><th>Iter</th><th>Instruction</th><th>Requested</th></tr></thead><tbody>${queue.map((q) => `<tr><td>${esc(q.slug)}</td><td>${esc(q.bucket)}</td><td>${q.iteration}</td><td>${esc(q.comment)}</td><td>${esc((q.requestedAt || "").slice(0, 10))}</td></tr>`).join("")}</tbody></table>` : '<p class="sub">Queue is empty.</p>'}
</body></html>`;
}

function formBody(req) {
  return new Promise((res) => {
    let d = "";
    req.on("data", (c) => { d += c; });
    req.on("end", () => res(Object.fromEntries(new URLSearchParams(d))));
  });
}

const server = createServer(async (req, res) => {
  const url = new URL(req.url, "http://127.0.0.1");
  const json = (code, obj) => { res.writeHead(code, { "content-type": "application/json" }); res.end(JSON.stringify(obj)); };
  const html = (code, body) => { res.writeHead(code, { "content-type": "text/html; charset=utf-8" }); res.end(body); };

  try {
    if (req.method === "GET" && url.pathname === "/") {
      return html(200, page({ blocks: loadBlocks(), queue: loadQueue(), message: null }));
    }
    if (req.method === "GET" && url.pathname === "/queue") {
      return html(200, queuePage(loadQueue()));
    }
    if (req.method === "GET" && url.pathname === "/health") {
      return json(200, { ok: true, blocks: loadBlocks().length, queue: loadQueue().length });
    }
    if (req.method === "POST" && url.pathname === "/decide") {
      const body = await formBody(req);
      const r = decide({ slug: body.slug, bucket: body.bucket, decision: body.decision, comment: body.comment });
      const committed = typeof r === "object" ? r.committed : Boolean(r);
      const learned = typeof r === "object" ? r.learned : null;
      const ambiguous = typeof r === "object" ? r.ambiguous : null;
      rebuildStaged();
      return html(200, page({
        blocks: loadBlocks(), queue: loadQueue(),
        message: {
          text: `${body.decision} recorded for ${body.slug}${committed ? " — committed to staging" : ""}`
            + (learned ? ` · learned third-party source: ${Object.keys(loadClasses()).length} class(es)` : "")
            + (ambiguous ? " · note mentions a third-party source AND edits — confirm before recording" : ""),
        },
      }));
    }
    if (req.method === "POST" && url.pathname === "/promote") {
      const r = promote();
      rebuildStaged();
      return html(200, page({
        blocks: loadBlocks(), queue: loadQueue(),
        message: r.promoted ? { text: `Promoted ${r.promoted} block(s) to main` } : { text: "No approved blocks to promote", error: true },
      }));
    }
    return html(404, "not found");
  } catch (e) {
    return html(500, page({ blocks: loadBlocks(), queue: loadQueue(), message: { text: e.message, error: true } }));
  }
});

server.listen(PORT, "127.0.0.1", () => {
  console.log(`Siterip review desk — http://127.0.0.1:${PORT}`);
  console.log(`staged blocks: ${STAGING}`);
  console.log(`staged site:   ${STAGED_SITE}`);
});
