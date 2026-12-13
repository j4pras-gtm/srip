#!/usr/bin/env python3
"""
load_data.py — Firecrawl → structured data loader for the StartupCredits rebuild.

Reproducible data pipeline (brief: "make it possible to refresh the data later").

    python scripts/load_data.py --crawl     # crawl reference pages, save raw, normalize
    python scripts/load_data.py             # normalize only (reuse raw)
    python scripts/load_data.py --list      # print the URL set

Sources (public reference site, read-only):
  https://www.startupcredits.dev/          listing pages supply the URL set
  /products/{slug}                          offer detail pages
  /credits/{slug}                          program detail pages

Raw Firecrawl responses are kept under data/raw/firecrawl/ for provenance.
Normalized output lands in data/imported/{products,credits}.json with per-row
provenance. Nothing here is presented as owner-confirmed: rows carry
status="imported_reference" until the owner reviews them.
"""
import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw", "firecrawl")
OUT = os.path.join(ROOT, "data", "imported")
OFFERS = os.path.join(ROOT, "data", "offers")
PROGRAMS = os.path.join(ROOT, "data", "programs")

API = "https://api.firecrawl.dev/v2/scrape"
REFERENCE = "https://www.startupcredits.dev"

PRODUCT_SLUGS = [
    "aws-activate-1k", "aws-activate-5k", "aws-activate-25k", "aws-activate-100k",
    "google-cloud-2k", "google-cloud-25k", "google-cloud-200k",
    "digitalocean-hatch-25k", "digitalocean-hatch-100k",
    "vultr-startup-5k", "vultr-startup-25k", "render-startup-50k",
    "github-for-startups", "github-copilot-10k",
    "openai-startup-2500", "openai-startup-25k", "vercel-ai-gateway-5k",
    "bundle-cloud-starter", "bundle-ai-stack", "bundle-full-stack",
]
CREDIT_SLUGS = [
    "google-cloud", "digitalocean", "aws", "render", "vultr",
    "github-copilot", "openai", "vercel-ai-gateway", "github",
]


def urls():
    return ([f"{REFERENCE}/products/{s}" for s in PRODUCT_SLUGS]
            + [f"{REFERENCE}/credits/{s}" for s in CREDIT_SLUGS])


def key():
    k = os.environ.get("FIRECRAWL_API_KEY")
    if not k:
        sys.exit("FIRECRAWL_API_KEY not set")
    return k


def slug_of(url):
    return re.sub(r"[^A-Za-z0-9]+", "_", re.sub(r"^https?://", "", url)).strip("_")


def scrape(url, attempts=8):
    body = json.dumps({"url": url, "formats": ["markdown", "links"]}).encode()
    for i in range(attempts):
        req = urllib.request.Request(
            API, data=body,
            headers={"Authorization": "Bearer " + key(), "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code != 429:
                raise
            wait = 6 * (i + 1)
            print(f"  429 on {url} — retry in {wait}s ({i+1}/{attempts})", flush=True)
            time.sleep(wait)
        except Exception as e:
            print(f"  transient error on {url}: {e}", flush=True)
            time.sleep(4)
    raise RuntimeError(f"failed after retries: {url}")


def crawl():
    os.makedirs(RAW, exist_ok=True)
    for n, url in enumerate(urls()):
        name = f"{n:02d}_{slug_of(url)}"
        md_path = os.path.join(RAW, name + ".md")
        if os.path.exists(md_path) and os.path.getsize(md_path) > 200:
            print(f"skip {url}")
            continue
        d = scrape(url)
        dd = d.get("data") or {}
        md = dd.get("markdown", "")
        with open(md_path, "w", encoding="utf-8") as f:
            f.write(md)
        with open(os.path.join(RAW, name + ".links.json"), "w", encoding="utf-8") as f:
            json.dump(dd.get("links") or [], f, indent=1)
        with open(os.path.join(RAW, name + ".raw.json"), "w", encoding="utf-8") as f:
            json.dump(d, f)
        print(f"ok {url} md={len(md)}")
        time.sleep(2.0)


# ---------------------------------------------------------------- parsing ---

def lines(md):
    return [l.rstrip() for l in md.replace("\r\n", "\n").split("\n")]


def section(lines_, heading):
    """Return the body lines under a '## heading' / '### heading' marker."""
    out, grab = [], False
    for l in lines_:
        if l.startswith("#"):
            grab = l.lstrip("#").strip().lower() == heading.lower()
            continue
        if grab:
            out.append(l)
    return out


def bullets(body):
    return [l[2:].strip() for l in body if l.startswith("- ")]


def numbered(body):
    out = []
    for l in body:
        m = re.match(r"^\d+\.\s*(.+)$", l)
        if m:
            out.append(m.group(1).strip())
    return out


def parse_faq(body):
    blocks, cur = [], []
    for l in body:
        if l.strip():
            cur.append(l.strip())
        elif cur:
            blocks.append(" ".join(cur))
            cur = []
    if cur:
        blocks.append(" ".join(cur))
    faq = []
    for i in range(0, len(blocks) - 1, 2):
        faq.append({"q": blocks[i], "a": blocks[i + 1]})
    if len(blocks) % 2:
        faq.append({"q": blocks[-1], "a": ""})
    return faq


def parse_product(md, url):
    L = lines(md)
    d = {"slug": url.rstrip("/").split("/")[-1], "url": url}
    m = re.search(r"!\[[^\]]*\]\(([^)]+)\)", md)
    if m:
        d["logo"] = m.group(1)
    spec_map = {"Provider": "provider", "Category": "category",
                "Face value": "faceValue", "Validity": "validity",
                "Account type": "accountType", "Delivery": "deliveryDays",
                "SKU": "sku"}
    for lab, key in spec_map.items():
        for l in L:
            if l.startswith(lab) and len(l) > len(lab):
                d[key] = l[len(lab):].strip()
                break
    for i, l in enumerate(L):
        if l.startswith("# "):
            d["name"] = l[2:].strip()
            for j in range(i + 1, min(i + 4, len(L))):
                if L[j].strip():
                    d["summary"] = L[j].strip()
                    break
            break
    m = re.search(r"\$([\d,]+)\$([\d,]+)\+?\s*face value\s*·?\s*\*\*save (\d+)%\*\*", md)
    if m:
        d["priceUSD"] = int(m.group(1).replace(",", ""))
        d["faceValueUSD"] = int(re.sub(r"\D", "", m.group(2)))
        d["savingsPct"] = int(m.group(3))
    m = re.search(r"(\d+)\s+(left in stock|in stock)\s*Delivered in\s+(.+)", md)
    if m:
        d["stock"] = int(m.group(1))
        d["stockLabel"] = m.group(2)
        d["deliveryDays"] = m.group(3).strip()
    m = re.search(r"Buy now — \$([\d,]+)", md)
    if m:
        d["ctaPriceUSD"] = int(m.group(1).replace(",", ""))
    d["bullets"] = bullets(section(L, "What you get"))
    d["includes"] = bullets(section(L, "What's included with this account"))
    d["requirements"] = bullets(section(L, "Buyer requirements"))
    d["howItWorks"] = numbered(section(L, "How it works"))
    d["faq"] = parse_faq(section(L, "Frequently asked questions"))
    rel = []
    for l in section(L, "Related products"):
        m = re.search(r"\[([^\]]+)\]\(([^)]+)\)", l)
        if m:
            rel.append({"name": m.group(1), "url": m.group(2)})
    d["related"] = rel
    d["status"] = "imported_reference"
    d["provenance"] = {"source": url, "crawled_at": os.environ.get("CRAWL_TIME")}
    return d


def parse_credit(md, url):
    L = lines(md)
    d = {"slug": url.rstrip("/").split("/")[-1], "url": url}
    m = re.search(r"!\[[^\]]*\]\(([^)]+)\)", md)
    if m:
        d["logo"] = m.group(1)
    for i, l in enumerate(L):
        if l.startswith("# "):
            d["name"] = l[2:].strip()
            for j in range(i + 1, min(i + 5, len(L))):
                if L[j].strip() and not L[j].startswith("["):
                    d["description"] = L[j].strip()
                    break
            break
    for lab, key in (("Amount", "creditValue"), ("Validity", "validity"),
                     ("Stage", "stage"), ("Region", "region"),
                     ("Category", "category")):
        for l in L:
            if l.startswith("- " + lab):
                d[key] = l[len(lab) + 2:].strip()
                break
    m = re.search(r"\[Apply on [^\]]+\]\(([^)]+)\)", md)
    if m:
        d["applyUrl"] = m.group(1)
    # numbered sections "01 — Overview"
    idx = [(i, l) for i, l in enumerate(L) if re.match(r"^\d{2} — ", l)]
    sections = []
    for n, (i, l) in enumerate(idx):
        end = idx[n + 1][0] if n + 1 < len(idx) else len(L)
        title = l.split("—", 1)[1].strip()
        seg = L[i + 1:end]
        heading = ""
        while seg and not seg[0].startswith("## "):
            seg.pop(0)
        if seg:
            heading = seg.pop(0).lstrip("#").strip()
        cut = len(seg)
        for k, x in enumerate(seg):
            if x.startswith("## ") or x.startswith("Ready to apply"):
                cut = k
                break
        body = "\n".join(seg[:cut]).strip()
        sections.append({"num": l[:2], "title": title, "heading": heading, "body": body})
    d["sections"] = sections
    for s in sections:
        if s["title"].lower() == "faq":
            d["faq"] = parse_faq(lines(s["body"]))
    # closing CTA copy lives after the last numbered section
    for i, l in enumerate(L):
        if l.startswith("Ready to apply"):
            for j in range(i + 1, min(i + 4, len(L))):
                if L[j].strip():
                    d["readyToApply"] = L[j].strip()
                    break
            break
    d["related"] = []
    for l in section(L, "Related credits"):
        m = re.search(r"\[([^\]]+)\]\(([^)]+)\)", l)
        if m and not m.group(2).startswith(REFERENCE):
            continue
        if m:
            d["related"].append({"name": m.group(1), "url": m.group(2)})
    d["status"] = "imported_reference"
    d["provenance"] = {"source": url, "crawled_at": os.environ.get("CRAWL_TIME")}
    return d


def normalize():
    os.makedirs(OUT, exist_ok=True)
    now = datetime.now(timezone.utc).isoformat()
    os.environ["CRAWL_TIME"] = now
    products, credits = [], []
    rawmap = {}
    for fn in os.listdir(RAW):
        if fn.endswith(".md"):
            rawmap[fn[:-3].split("_", 1)[1]] = os.path.join(RAW, fn)
    for url in urls():
        slug = slug_of(url)
        p = rawmap.get(slug)
        if not p:
            print(f"missing raw for {url} — run --crawl")
            continue
        md = open(p, encoding="utf-8").read()
        row = parse_product(md, url) if "/products/" in url else parse_credit(md, url)
        row["provenance"]["crawled_at"] = now
        (products if "/products/" in url else credits).append(row)
    with open(os.path.join(OUT, "products.json"), "w", encoding="utf-8") as f:
        json.dump(products, f, indent=2, ensure_ascii=False)
    with open(os.path.join(OUT, "credits.json"), "w", encoding="utf-8") as f:
        json.dump(credits, f, indent=2, ensure_ascii=False)

    # one JSON file per page — canonical store, one offer page = one file
    for d in (OFFERS, PROGRAMS):
        os.makedirs(d, exist_ok=True)
        for fn in os.listdir(d):
            if fn.endswith(".json"):
                os.remove(os.path.join(d, fn))
    index = []
    for r in products:
        with open(os.path.join(OFFERS, r["slug"] + ".json"), "w", encoding="utf-8") as f:
            json.dump(r, f, indent=2, ensure_ascii=False)
        index.append({"slug": r["slug"], "name": r.get("name"),
                      "status": r.get("status"), "file": f"data/offers/{r['slug']}.json"})
    for r in credits:
        with open(os.path.join(PROGRAMS, r["slug"] + ".json"), "w", encoding="utf-8") as f:
            json.dump(r, f, indent=2, ensure_ascii=False)
    for name, rows in (("offers", index),):
        with open(os.path.join(OFFERS, "index.json"), "w", encoding="utf-8") as f:
            json.dump({"count": len(rows), "items": rows}, f, indent=2, ensure_ascii=False)
    print(f"offer files={len(index)} -> data/offers/<slug>.json; program files -> data/programs/<slug>.json")
    prov = {
        "imported_at": now,
        "tool": "Firecrawl v2 (/v2/scrape, markdown+links)",
        "reference": REFERENCE,
        "counts": {"products": len(products), "credits": len(credits)},
        "urls": urls(),
        "status_policy": "every row status=imported_reference until owner review",
    }
    with open(os.path.join(OUT, "provenance.json"), "w", encoding="utf-8") as f:
        json.dump(prov, f, indent=2, ensure_ascii=False)
    print(f"products={len(products)} credits={len(credits)} -> {OUT}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--crawl", action="store_true")
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()
    if a.list:
        print("\n".join(urls()))
    elif a.crawl:
        crawl()
        normalize()
    else:
        normalize()
