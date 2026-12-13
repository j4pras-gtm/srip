#!/usr/bin/env python3
"""
build.py — Siterip Deals & Offers directory generator.

Reads   data/imported/credit-cards.json   (deal card fields)
        data/programs/*.json              (deal long-form content)
        data/offers/*.json               (offer records)
Writes  a complete static site: home, /deals, /offers, /categories, /about,
        /community, /deals/<slug>, /offers/<slug>, plus compatibility aliases.

One normalized schema drives both content kinds; appending a JSON record needs
no component or route change.

Brand/domain: siterip.dev. No reference-site strings appear in the output.
"""
import html
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = os.path.join(ROOT, "site")
DOMAIN = "siterip.dev"
BRAND = "Siterip"

# Owner-supplied WhatsApp community URL has NOT been provided. Kept as an
# explicit placeholder — never presented as a working link.
COMMUNITY = "https://chat.whatsapp.com/REPLACE_WITH_COMMUNITY_LINK"

CATEGORIES = {
    "cloud":    ("Cloud & infra",     "Compute, storage, deployment, and infrastructure deals.", "blue"),
    "ai":       ("AI & data",         "Model usage, GPU time, evaluation, and data tools.",       "green"),
    "devtools": ("Developer tools",   "Source control, CI/CD, security, and product tools.",      "orange"),
    "growth":   ("Growth & ops",      "Analytics, activation, and go-to-market tooling.",         "growth"),
    "bundle":   ("Bundles",           "Combined multi-provider credit bundles.",                 "cloud"),
}
CAT_TONE = {"cloud": "cloud", "ai": "ai", "devtools": "dark", "growth": "growth", "bundle": "cloud"}
CAT_KEY = {"cloud": "cloud", "ai": "ai", "devtools": "devtools",
           "dev tools": "devtools", "growth": "growth", "bundle": "bundle", "bundles": "bundle"}

SECTION_IDS = ["overview", "whats-included", "eligibility", "how-to-apply", "tips", "faq"]

DEAL_LINK_FIXES = {
    # imported source pointed OpenAI at openai.com/forum/ (404); official page is /startups/
    "openai": "https://openai.com/startups/",
}

# populated by main() before normalization, so reference links can be validated
VALID_DEAL_SLUGS = set()
VALID_OFFER_SLUGS = set()


def esc(s):
    return html.escape(str(s or ""), quote=True)


def load(p):
    with open(os.path.join(ROOT, p), encoding="utf-8") as f:
        return json.load(f)


def load_dir(p):
    out = []
    d = os.path.join(ROOT, p)
    for fn in sorted(os.listdir(d)):
        if fn.endswith(".json") and fn != "index.json":
            out.append(load(os.path.join(p, fn)))
    return out


def local_path(path):
    """Map a reference-site path onto this site's routes."""
    p = path.split("#")[0].split("?")[0]
    q = ""
    if "?" in path:
        q = "?" + path.split("?", 1)[1]
    if p in ("", "/"):
        return "/" + q
    if p == "/credits":
        return "/deals/" + q
    if p.startswith("/credits/"):
        slug = p[len("/credits/"):].strip("/")
        return (f"/deals/{slug}/" if slug in VALID_DEAL_SLUGS else "/deals/") + q
    if p == "/products":
        return "/offers/" + q
    if p.startswith("/products/"):
        slug = p[len("/products/"):].strip("/")
        return (f"/offers/{slug}/" if slug in VALID_OFFER_SLUGS else "/offers/") + q
    if p == "/contact":
        return "/community/"
    if p == "/categories":
        return "/categories/"
    if p.startswith(("/deals/", "/offers/", "/about", "/community")):
        return path
    return "/"


def fix_ref_links(s):
    """Replace reference-site links with this site's routes.

    The output must not reference the reference domain.
    """
    def repl(m):
        text, url = m.group(1), m.group(2)
        if not re.match(r"^https?://(?:www\.)?startupcredits\.dev(?:/|$)", url):
            return m.group(0)
        path = re.sub(r"^https?://(?:www\.)?startupcredits\.dev", "", url) or "/"
        return f"[{text}]({local_path(path)})"
    return re.sub(r"\[([^\]]+)\]\(([^)]+)\)", repl, s or "")


ICON_DIR = os.path.join(SITE, "assets", "icons")
ICONS = {fn[:-4] for fn in os.listdir(ICON_DIR) if fn.endswith(".svg")} if os.path.isdir(ICON_DIR) else set()


def resolve_icon(logo):
    """Reduce a logo reference to a vendored icon slug ('' if unavailable)."""
    if not logo:
        return ""
    if str(logo).startswith("http"):
        parts = str(logo).rstrip("/").split("/")
        slug = parts[-2] if parts[-1].lower() in ("ffffff", "white") else parts[-1]
    else:
        slug = str(logo)
    slug = slug.strip()
    return slug if slug in ICONS else ""


def logo_inner(e, size):
    slug = e.get("logo") or ""
    if slug:
        return f'<img src="/assets/icons/{esc(slug)}.svg" alt="" width="{size}" height="{size}">'
    return (f'<span class="logo-mono" style="font-size:{max(14, int(size * 0.45))}px">'
            f'{esc((e.get("name") or "?")[0])}</span>')


def scrub_brand(s):
    """Remove the reference brand from structured fields (provider, tags, name-ish)."""
    return re.sub(r"Startup\s*Credits?", "Siterip", s or "")


NEUTRAL_PHRASES = [
    ("for early-stage founders", "for early-stage teams"),
    ("for early-stage Founders", "for early-stage teams"),
    ("early-stage founders", "early-stage teams"),
    ("early-stage Founders", "early-stage teams"),
    ("founders who", "teams who"),
    ("Founders who", "Teams who"),
    ("founder community", "team community"),
    ("Founder community", "Team community"),
    ("founder-first", "team-first"),
    ("for founders", "for teams"),
    ("for Founders", "for Teams"),
    ("For founders", "For teams"),
    ("eligible founders", "eligible teams"),
    ("Eligible founders", "Eligible teams"),
    ("founders receive", "teams receive"),
    ("Founder mentorship", "Mentorship"),
    ("founder mentorship", "mentorship"),
]


def neutralize(s):
    """Audience-neutral prose and brand scrub.

    Phrase-level only: provider programme names such as "AWS Activate Founders"
    are proper nouns and are left intact. Applied at build time so the raw
    imported JSON keeps the original wording.
    """
    s = re.sub(r"Startup\s*Credits?", "Siterip", s or "")
    for a, b in NEUTRAL_PHRASES:
        s = s.replace(a, b)
    return s


def md_text(s):
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s or "")
    s = s.replace("**", "").replace("*", "")
    return re.sub(r"\s+", " ", s).strip()


def md_inline(s):
    s = esc(s)
    s = re.sub(r'\[([^\]]+)\]\(([^)]+)\)', r'<a href="\2">\1</a>', s)
    s = re.sub(r'\*\*([^*]+)\*\*', r'<strong>\1</strong>', s)
    s = re.sub(r'(?<![\w*])\*([^*\n]+)\*(?![\w*])', r'<em>\1</em>', s)
    return s


def md_block(text):
    out, para, ul, ol = [], [], [], []

    def flush_para():
        if para:
            out.append("<p>" + md_inline(" ".join(para)) + "</p>")
            para.clear()

    def flush_lists():
        if ul:
            out.append("<ul>" + "".join(f"<li>{md_inline(i)}</li>" for i in ul) + "</ul>")
            ul.clear()
        if ol:
            out.append("<ol>" + "".join(f"<li>{md_inline(i)}</li>" for i in ol) + "</ol>")
            ol.clear()

    for line in (text or "").split("\n"):
        st = line.strip()
        if st.startswith("- "):
            flush_para()
            if ol:
                out.append("<ol>" + "".join(f"<li>{md_inline(i)}</li>" for i in ol) + "</ol>")
                ol.clear()
            ul.append(st[2:])
        elif re.match(r"^\d+\.\s+", st):
            flush_para()
            if ul:
                out.append("<ul>" + "".join(f"<li>{md_inline(i)}</li>" for i in ul) + "</ul>")
                ul.clear()
            ol.append(re.sub(r"^\d+\.\s+", "", st))
        elif st:
            flush_lists()
            para.append(st)
        else:
            flush_para()
            flush_lists()
    flush_para()
    flush_lists()
    return "\n".join(out)


# ------------------------------------------------------------------ data -----

def normalize_deals(cards, progs):
    out = []
    for c in cards:
        slug = c["page"].split("/")[-1]
        p = progs.get(slug, {})
        secs = {s["title"].strip().lower(): s for s in p.get("sections", [])}
        eligibility = md_text(secs.get("eligibility", {}).get("body", ""))
        out.append({
            "kind": "deal",
            "slug": slug,
            "provider": scrub_brand(c["provider"]),
            "name": c["name"],
            "value": c["amount"],
            "valueLabel": "in credits",
            "category": CATEGORIES.get(CAT_KEY.get(str(c["category"]).strip().lower(), "cloud"),
                                       (c["category"], "", "cloud"))[0],
            "categoryKey": CAT_KEY.get(str(c["category"]).strip().lower(), "cloud"),
            "duration": c.get("expires", ""),
            "description": c["summary"],
            "eligibility": eligibility,
            "tags": [scrub_brand(t) for t in c.get("tags", [])],
            "featured": False,
            "tone": CAT_TONE.get(c["category"], "dark"),
            "verified": True,
            "status": "verified",
            "sourceUrl": DEAL_LINK_FIXES.get(slug, c["link"]),
            "communityCta": "Join the WhatsApp community",
            "communityLink": COMMUNITY,
            "logo": resolve_icon(c["logo"]),
            "brand": c["brand"],
            "handle": c.get("handle", ""),
            "sections": p.get("sections", []),
            "faq": p.get("faq", []),
            "path": f"/deals/{slug}/",
        })
    for d in out:
        d["description"] = neutralize(d["description"])
        d["eligibility"] = neutralize(d["eligibility"])
        for s in d["sections"]:
            s["heading"] = neutralize(s["heading"])
            s["body"] = neutralize(fix_ref_links(s["body"]))
        for q in d["faq"]:
            q["q"] = neutralize(q["q"])
            q["a"] = neutralize(fix_ref_links(q["a"]))
        d["eligibilityShort"] = d["eligibility"][:220] or "See the provider's official program page for current eligibility."
    return out


def normalize_offers(offers):
    out = []
    for o in offers:
        cat = CAT_KEY.get(str(o.get("category", "cloud")).strip().lower(), "cloud")
        catname = CATEGORIES.get(cat, (cat.title(), "", "cloud"))[0]
        sections = [
            {"num": "01", "title": "Overview", "heading": f"What {o['name']} includes",
             "body": o.get("summary", "")},
            {"num": "02", "title": "What you get", "heading": "What you get",
             "body": "\n".join("- " + b for b in o.get("bullets", []))},
            {"num": "03", "title": "What's included", "heading": "What's included with this offer",
             "body": "\n".join("- " + b for b in o.get("includes", []))},
            {"num": "04", "title": "Requirements", "heading": "Who this offer fits",
             "body": "\n".join("- " + b for b in o.get("requirements", []))},
            {"num": "05", "title": "How it works", "heading": "How it works",
             "body": "\n".join(f"{i+1}. {s}" for i, s in enumerate(o.get("howItWorks", [])))},
        ]
        eligibility = " ".join(o.get("requirements", []))
        out.append({
            "kind": "offer",
            "slug": o["slug"],
            "provider": scrub_brand(o.get("provider", "")),
            "name": o["name"],
            "value": o.get("faceValue", "Custom"),
            "valueLabel": "face value",
            "category": catname,
            "categoryKey": cat,
            "duration": o.get("validity", ""),
            "description": o.get("summary", ""),
            "eligibility": eligibility,
            "tags": [scrub_brand(t) for t in [catname, o.get("deliveryDays", ""), o.get("accountType", "")] if t][:3],
            "featured": False,
            "tone": CAT_TONE.get(cat, "dark"),
            "verified": False,
            "status": "placeholder",
            "sourceUrl": o.get("url", ""),
            "communityCta": "Join the WhatsApp community",
            "communityLink": COMMUNITY,
            "logo": resolve_icon(o.get("logo", "")),
            "brand": "#131313",
            "handle": "",
            "sections": sections,
            "faq": o.get("faq", []),
            "path": f"/offers/{o['slug']}/",
            "priceUSD": o.get("priceUSD"),
            "stock": o.get("stock"),
            "deliveryDays": o.get("deliveryDays", ""),
            "sku": o.get("sku", ""),
        })
    for e in out:
        e["description"] = neutralize(e["description"])
        e["eligibility"] = neutralize(e["eligibility"])
        e["sourceUrl"] = ""   # provenance lives in data/offers/<slug>.json, not in the site output
        for s in e["sections"]:
            s["heading"] = neutralize(s["heading"])
            s["body"] = neutralize(fix_ref_links(s["body"]))
        for q in e["faq"]:
            q["q"] = neutralize(q["q"])
            q["a"] = neutralize(fix_ref_links(q["a"]))
        e["eligibilityShort"] = e["eligibility"][:220] or "See the entry details for current availability and fit."
    return out


def mark_featured(entries, n=3):
    for e in entries:
        e["featured"] = False

    def val(e):
        m = re.sub(r"[^\d.]", "", str(e["value"]).split("+")[0])
        try:
            return float(m)
        except ValueError:
            return 0.0
    for e in sorted(entries, key=val, reverse=True)[:n]:
        e["featured"] = True


# --------------------------------------------------------------- chrome ------

def header(active):
    def link(href, label):
        cls = ' class="active"' if href == active else ""
        return f'<a href="{href}"{cls}>{label}</a>'
    nav = "".join([
        link("/", "Home"),
        link("/deals/", "Deals"),
        link("/offers/", "Offers"),
        link("/categories/", "Categories"),
        link("/about/", "About"),
        link("/community/", "Community"),
    ])
    return f"""<header class="site-header">
  <a class="logo" href="/" aria-label="{BRAND} home"><span class="logo-word">Site<span>rip</span></span></a>
  <nav class="main-nav " aria-label="Primary navigation">{nav}<a href="{COMMUNITY}" target="_blank" rel="noreferrer" class="nav-contact">Join community</a></nav>
  <button class="menu-button" aria-label="Open menu" aria-expanded="false">&#8801;</button>
</header>"""


def footer():
    return f"""<footer class="site-footer">
  <div class="footer-top">
    <div class="footer-brand">
      <a class="logo" href="/" aria-label="{BRAND} home"><span class="logo-word">Site<span>rip</span></span></a>
      <p>A calmer way to find the deals and offers that make building a little lighter.</p>
    </div>
    <div class="footer-links">
      <div>
        <span class="footer-label">Browse</span>
        <a href="/deals/">All deals</a>
        <a href="/offers/">Offers</a>
        <a href="/categories/">Categories</a>
      </div>
      <div>
        <span class="footer-label">Community</span>
        <a href="/about/">About</a>
        <a href="/community/">Join community</a>
        <a href="{COMMUNITY}" target="_blank" rel="noreferrer">WhatsApp</a>
      </div>
    </div>
  </div>
  <div class="footer-bottom">
    <span>&copy; <span data-year>2026</span> {BRAND} &middot; {DOMAIN}</span>
    <span>Built for people who keep moving <span class="footer-dot">&#9679;</span></span>
    <span><a href="/about/">Privacy</a> <a href="/about/">Terms</a></span>
  </div>
</footer>"""


def page(title, desc, body, active, extra_css=""):
    css = '<link rel="stylesheet" href="/assets/css/site.css">'
    if extra_css:
        css += f'\n<link rel="stylesheet" href="/assets/css/{extra_css}">'
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="https://{DOMAIN}{active}">
<link rel="icon" type="image/svg+xml" href="/assets/img/logo.svg">
{css}
<link rel="stylesheet" href="/assets/css/chrome.css">
</head>
<body>
{header(active)}
{body}
{footer()}
<script src="/assets/js/site.js"></script>
</body>
</html>
"""


def redirect(target):
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta http-equiv="refresh" content="0; url={target}">
<title>{BRAND}</title></head>
<body><p>Redirecting to <a href="{target}">{esc(target)}</a></p></body></html>"""


def write(path, content):
    full = os.path.join(SITE, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8") as f:
        f.write(content)


# ------------------------------------------------------------- components ----

def provider_strip(deals):
    imgs = "".join(
        f'<img src="/assets/icons/{esc(d["logo"])}.svg" alt="{esc(d["provider"])}" loading="lazy">'
        for d in deals)
    return f"""<section class="provider-strip">
  <div class="section-shell provider-inner">
    <p>Deals and offers from leading providers</p>
    <div class="provider-list">{imgs}</div>
  </div>
</section>"""


def offer_card(e):
    status = ('<span><i>&#10003;</i> Verified</span>' if e["verified"]
              else '<span><i>&#9679;</i> Placeholder</span>')
    return f"""<article class="offer-card " tabindex="0" data-slug="{esc(e['slug'])}" onclick="location.href='{e['path']}'">
  <div class="offer-card-cover {esc(e['tone'])}"><span class="offer-logo">{esc(e['name'][0])}</span><span class="card-arrow">&#8599;</span></div>
  <div class="offer-card-top"><span class="provider-chip">{esc(e['provider'])}</span>{'<span class="featured-chip">Featured</span>' if e['featured'] else ''}</div>
  <div class="offer-card-main"><div><h3>{esc(e['name'])}</h3><p>{esc(e['description'])}</p></div><span class="card-arrow">&#8599;</span></div>
  <div class="offer-card-meta"><span><b>{esc(e['value'])}</b> {esc(e['valueLabel'])}</span><span>{esc(e['category'])}</span><span>{esc(e['duration'])}</span></div>
  <div class="offer-card-footer">{status}<a class="view-label" href="{e['path']}">View {e['kind']} &#8599;</a></div>
</article>"""


def category_cards(deals, offers):
    counts = {}
    for e in deals + offers:
        counts[e["categoryKey"]] = counts.get(e["categoryKey"], 0) + 1
    cards = []
    for key, (name, blurb, color) in CATEGORIES.items():
        if key not in counts:
            continue
        n = counts[key]
        cards.append(f"""<a class="category-card {color}" href="/deals/?category={key}">
  <span class="category-arrow">&#8599;</span>
  <h3>{esc(name)}</h3><p>{esc(blurb)}</p>
  <span class="category-count">{n} {('deal' if n == 1 else 'deals')}<span>&#8599;</span></span>
</a>""")
    return "".join(cards), len(counts)


FAQ_HOME = [
    ("What is a deal?",
     "A deal can be a credit, discount, promotion, or other time-bound value from a provider. Each entry shows what it is, who it may fit, and what to do next."),
    ("What is an offer?",
     "An offer is a custom credit arrangement supplied directly by the site owner, rather than issued by the provider. Offers use the same structure and pages as deals."),
    ("How do I get the latest details?",
     "Each entry links to a unique landing page, and that page is where the community option for that entry appears. Community messages link back to the same landing page."),
    ("Are deals verified?",
     "Entries carry a status. Verified entries have been checked against the provider's official page; placeholder entries are still being reviewed and are marked as such."),
    ("Can I use more than one deal?",
     "Usually yes. Most provider programs are independent, but each provider sets its own terms. Check the eligibility notes on the entry you are considering."),
    ("Do I need an account to browse?",
     "No. Browsing the directory is open. The community is optional and is presented on each entry's landing page."),
]


def faq_block(items, start_open=True):
    out = []
    for i, (q, a) in enumerate(items):
        open_ = (i == 0 and start_open)
        out.append(
            f'<div class="faq-item{" open" if open_ else ""}">'
            f'<button aria-expanded="{"true" if open_ else "false"}"><span>{esc(q)}</span>'
            f'<i>{"&minus;" if open_ else "+"}</i></button><p>{esc(a)}</p></div>')
    return "".join(out)


# ------------------------------------------------------------------ pages ----

def home(deals, offers):
    cats, ncat = category_cards(deals, offers)
    feat = [d for d in deals if d["featured"]]
    body = f"""<main>
<section class="hero section-shell">
  <div class="hero-copy">
    <p class="eyebrow"><span class="eyebrow-line"></span> Curated directory <span class="eyebrow-line"></span></p>
    <h1>Every useful deal, in<br><em>one</em> clean directory.</h1>
    <p class="hero-lede">A neutral index of credits, discounts, and promotions across cloud, AI, software, and everyday services &mdash; organized, current, and easy to browse.</p>
    <div class="hero-actions"><a class="button button-primary" href="/deals/">Browse all deals</a><a class="button button-secondary" href="/offers/">Explore offers</a></div>
    <p class="hero-status"><span class="status-square"></span> {len(deals)} deals &middot; {len(offers)} offers &middot; updated regularly</p>
  </div>
</section>
{provider_strip(deals)}
<section class="featured section-shell">
  <div class="section-kicker "><span class="section-name">Featured deals</span></div>
  <div class="section-heading-row">
    <div><h2>Hand-picked deals with<br><em>useful value.</em></h2></div>
    <div class="heading-aside"><p>A curated selection of credits, discounts, and promotions worth opening first.</p><a class="arrow-link " href="/deals/">See all deals <span>&rarr;</span></a></div>
  </div>
  <div class="featured-grid">{''.join(offer_card(d) for d in feat)}</div>
</section>
<section class="categories-section">
  <div class="section-shell">
    <div class="section-kicker "><span class="section-name">Categories</span></div>
    <div class="section-heading-row">
      <div><h2>Find deals across<br>the entire <em>stack.</em></h2></div>
      <div class="heading-aside"><p>Browse by type, use case, or the kind of value you are looking for.</p><a class="arrow-link " href="/categories/">All categories <span>&rarr;</span></a></div>
    </div>
    <div class="category-grid">{cats}</div>
  </div>
</section>
<section class="metrics-section">
  <div class="section-shell metrics-grid">
    <div class="metric"><strong>{len(deals):02d}</strong><span>deals</span></div>
    <div class="metric"><strong>{len(offers):02d}</strong><span>offers</span></div>
    <div class="metric"><strong>{ncat:02d}</strong><span>categories</span></div>
    <div class="metric"><strong>01</strong><span>community loop</span></div>
  </div>
</section>
<section class="faq-section section-shell">
  <div class="section-kicker "><span class="section-name">Questions</span></div>
  <div class="faq-layout">
    <div><h2>Before you<br><em>join.</em></h2><p>Keep the useful questions close. Join when you are ready for current deal details and custom offers.</p></div>
    <div class="faq-list">{faq_block(FAQ_HOME)}</div>
  </div>
</section>
</main>"""
    return page(f"{BRAND} — Deals, offers and credits in one directory",
                "A neutral directory of deals (credits, discounts, promotions) and owner-supplied offers.",
                body, "/")


def catalog(kind, entries, active):
    label = "Deals" if kind == "deal" else "Offers"
    blurb = ("credits, discounts, and promotions" if kind == "deal" else "custom offers")
    cats = "".join(
        f'<button data-cat="{k}">{esc(v[0])}</button>'
        for k, v in CATEGORIES.items() if any(e["categoryKey"] == k for e in entries))
    body = f"""<main>
<section class="collection-page section-shell">
  <div class="collection-hero">
    <div>
      <p class="eyebrow"><span class="eyebrow-line"></span> The {label.lower()} directory</p>
      <h1>{label} worth<br><em>opening.</em></h1>
    </div>
    <p class="collection-lede">Browse {blurb} by the category or use case you are looking for. Every entry uses the same normalized JSON structure.</p>
  </div>
  <div class="directory-toolbar">
    <label class="search-box"><span>&#9935;</span><input id="deal-search" type="search" placeholder="Search {label.lower()}, providers, or uses"></label>
    <div class="filter-row"><button class="selected" data-cat="all">All {label.lower()}</button>{cats}</div>
  </div>
  <div class="results-meta"><span><b id="result-count">{len(entries)}</b> {label.lower()} in view</span><span>Normalized JSON <i class="tiny-dot"></i></span></div>
  <div class="directory-grid" id="directory-grid"></div>
  <div class="empty-state" id="empty-state" hidden>
    <p><strong>No matches.</strong></p>
    <p>Try a different search term or clear the category filter.</p>
  </div>
</section>
</main>
<script>window.DIRECTORY_KIND = "{kind}"; window.DIRECTORY_DATA = {json.dumps(entries, ensure_ascii=False)};</script>"""
    return page(f"{label} — {BRAND}", f"{label} worth opening: {blurb}.", body, active)


def categories_page(deals, offers):
    cats, ncat = category_cards(deals, offers)
    body = f"""<main>
<section class="collection-page section-shell">
  <div class="collection-hero">
    <div>
      <p class="eyebrow"><span class="eyebrow-line"></span> Categories</p>
      <h1>Every category,<br><em>one place.</em></h1>
    </div>
    <p class="collection-lede">{len(deals)} deals and {len(offers)} offers across {ncat} categories. Pick a category to filter the directory.</p>
  </div>
  <div class="category-page-grid category-grid">{cats}</div>
</section>
</main>"""
    return page(f"Categories — {BRAND}", "Browse deals and offers by category.", body, "/categories/")


def about_page(deals, offers):
    body = f"""<main class="simple-page section-shell">
  <p class="eyebrow"><span class="eyebrow-line"></span> About the directory</p>
  <h1>A clearer way to<br><em>find value.</em></h1>
  <div class="simple-grid">
    <div>
      <p class="lead-copy">This directory brings credits, discounts, promotions, and custom offers into one neutral browsing experience.</p>
      <p>Every entry is a normalized JSON record. The same record renders as a homepage card, a catalog result, or a full landing page without changing the content model.</p>
      <p><strong>Deals</strong> are provider-issued credits, discounts, and promotions. <strong>Offers</strong> are custom credit arrangements supplied by the site owner. The directory accepts no submissions.</p>
      <p>Entries carry a status: <strong>verified</strong> means the entry has been checked against the provider's official page; <strong>placeholder</strong> means it is still being reviewed and nothing on it should be treated as final.</p>
    </div>
    <div class="principles">
      <div><span>01</span><b>Neutral by default</b><p>Useful across audiences and categories, not framed for one kind of reader.</p></div>
      <div><span>02</span><b>One shared structure</b><p>Deals and offers use the same schema, cards, and landing pages.</p></div>
      <div><span>03</span><b>Community connected</b><p>Every entry landing page carries the entry-specific community link.</p></div>
      <div><span>04</span><b>Append-only content</b><p>Adding an entry means appending a JSON record, not editing components.</p></div>
    </div>
  </div>
  <div class="about-band"><span>Data note</span><p>Append new deal or offer JSON to the data layer. The homepage, catalogs, cards, and landing pages update through shared components. Nothing on this page is hardcoded per entry.</p></div>
</main>"""
    return page(f"About — {BRAND}", "What this directory is and how entries are added.", body, "/about/")


def community_page():
    body = f"""<main class="simple-page section-shell contact-page">
  <p class="eyebrow"><span class="eyebrow-line"></span> The community loop</p>
  <h1>Deals in the site.<br><em>Updates in WhatsApp.</em></h1>
  <div class="contact-layout">
    <div>
      <p class="lead-copy">Every deal and custom offer points to the community. Every community message points back to its specific site page.</p>
      <p>This keeps the current details close to the people who want them while leaving the directory open and easy to browse.</p>
      <p>For a specific entry, the entry's own landing page is the canonical join point, and it shows the exact path that community messages should link back to:</p>
      <p class="detail-community__path">/deals/&lt;slug&gt;/ &nbsp;&middot;&nbsp; /offers/&lt;slug&gt;/</p>
      <p>General joins are available here, in the header, and in the footer.</p>
    </div>
    <div class="contact-success">
      <span>&#8599;</span>
      <h3>Join the WhatsApp community.</h3>
      <p>The live community link is a configurable placeholder for now. Nothing is presented as a working destination until the owner supplies it.</p>
      <a class="button button-primary" href="{COMMUNITY}" target="_blank" rel="noreferrer">Open WhatsApp <span>&#8599;</span></a>
    </div>
  </div>
</main>"""
    return page(f"Community — {BRAND}",
                "Join the community; entry landing pages carry the entry-specific link.",
                body, "/community/")


def detail_page(e, related):
    brand = esc(e["brand"])
    secs = list(e["sections"])
    if e["faq"] and not any(s["title"].strip().lower() == "faq" for s in secs):
        secs.append({"num": f"{len(secs) + 1:02d}", "title": "FAQ",
                     "heading": "Common questions", "body": ""})
    blocks, toc = [], []
    for n, s in enumerate(secs):
        sid = SECTION_IDS[n] if n < len(SECTION_IDS) else f"section-{n+1}"
        is_faq = s["title"].strip().lower() == "faq"
        title = "Common questions" if is_faq else esc(s.get("heading") or s["title"])
        toc.append(f'<li><a href="#{sid}"><span>{esc(s["num"])}</span>{esc(s["title"])}</a></li>')
        if is_faq:
            inner = '<div class="detail-faq">' + "".join(
                f'<details class="detail-faq-item"{(" open" if i == 0 else "")}>'
                f'<summary>{esc(q["q"])}</summary><p>{esc(q["a"])}</p></details>'
                for i, q in enumerate(e["faq"])) + "</div>"
        else:
            cls = " detail-section--checks" if n == 1 else ""
            inner = md_block(s["body"])
        blocks.append(
            f'<section id="{sid}" class="detail-section{cls}">\n'
            f'  <span class="detail-section__eyebrow">{esc(s["num"])} &mdash; {esc(s["title"])}</span>\n'
            f'  <h2 class="detail-section__title">{title}</h2>\n  {inner}\n</section>')
    sections = "\n\n".join(blocks)
    toc_html = "\n".join(toc)
    rel_html = "".join(
        f'<a class="related-card" href="{r["path"]}"><h3>{esc(r["name"])}</h3>'
        f'<p>{esc(r["value"])} &middot; {esc(r["duration"])}</p></a>' for r in related)
    status_tag = ('<span class="entry-tag entry-tag--verified">Verified</span>' if e["verified"]
                  else '<span class="entry-tag entry-tag--placeholder">Placeholder</span>')
    kind_tag = f'<span class="entry-tag entry-tag--kind">{esc(e["kind"].capitalize())}</span>'
    tags = "".join(f'<span class="entry-tag">{esc(t)}</span>' for t in e["tags"])
    if e["kind"] == "deal" and e["sourceUrl"]:
        cta_primary = (f'<a class="button button-primary" href="{esc(e["sourceUrl"])}" '
                       f'target="_blank" rel="noopener">Apply on {esc(e["provider"])} &rarr;</a>')
    else:
        cta_primary = (f'<a class="button button-primary" href="{COMMUNITY}" target="_blank" '
                       f'rel="noreferrer">{esc(e["communityCta"])}</a>')
    back = "/deals/" if e["kind"] == "deal" else "/offers/"
    backlabel = "All deals" if e["kind"] == "deal" else "All offers"

    body = f"""<main>
<div class="detail-page__banner" style="--dc:{brand}"></div>
<section class="detail-page__hero">
  <div class="container">
    <nav class="entry-breadcrumb" aria-label="Breadcrumb">
      <a href="/">Home</a> <span>/</span>
      <a href="{back}">{backlabel}</a> <span>/</span>
      <span>{esc(e["name"])}</span>
    </nav>
    <div class="detail-page__lockup">
      <div class="detail-page__logo" style="--dc:{brand}">
        {logo_inner(e, 44)}
      </div>
      <div></div>
      <div class="detail-page__amount">
        <span class="detail-page__amount-num">{esc(e["value"])}</span>
        <span class="detail-page__amount-lbl">{esc(e["valueLabel"])}</span>
      </div>
    </div>
    <div class="detail-page__title-row">
      <p class="detail-page__provider">{esc(e["provider"])}</p>
      <h1 class="detail-page__title">{esc(e["name"])}</h1>
      <p class="detail-page__summary">{esc(e["description"])}</p>
      <div class="detail-page__badges">{kind_tag}{status_tag}</div>
      <div class="detail-page__tags">{tags}</div>
      <div class="detail-page__cta">
        {cta_primary}
        <a class="button button-secondary" href="{back}">{backlabel}</a>
      </div>
    </div>
  </div>
</section>

<section class="detail-facts">
  <div class="container">
    <ul class="detail-facts__list">
      <li><span class="detail-facts__lbl">Value</span><span class="detail-facts__val">{esc(e["value"])}</span></li>
      <li><span class="detail-facts__lbl">Category</span><span class="detail-facts__val">{esc(e["category"])}</span></li>
      <li><span class="detail-facts__lbl">Duration</span><span class="detail-facts__val">{esc(e["duration"])}</span></li>
      <li><span class="detail-facts__lbl">Status</span><span class="detail-facts__val">{'Verified' if e['verified'] else 'Placeholder'}</span></li>
      <li><span class="detail-facts__lbl">Type</span><span class="detail-facts__val">{esc(e["kind"].capitalize())}</span></li>
    </ul>
  </div>
</section>

<div class="container">
  <div class="detail-body">
    <article class="detail-main">
          {sections}
    </article>
    <aside class="detail-aside">
      <div class="detail-apply" style="--dc:{brand}">
        <div class="detail-apply__head">
          <div class="detail-apply__logo">{logo_inner(e, 22)}</div>
          <div>
            <p class="detail-apply__provider">{esc(e["provider"])}</p>
            <p class="detail-apply__amount">{esc(e["value"])}</p>
          </div>
        </div>
        {cta_primary}
        <p class="detail-apply__note">Apply directly. No fees, no referrals.</p>
      </div>
      <div class="detail-community">
        <p class="detail-community__title">{esc(e["communityCta"])}</p>
        <p class="detail-community__copy">This is the entry-specific community link for {esc(e["name"])}. Community messages for this entry point back to the page you are on now.</p>
        <p class="detail-community__path">{esc(e["path"])}</p>
        <a class="button button-primary detail-apply__btn" href="{COMMUNITY}" target="_blank" rel="noreferrer">{esc(e["communityCta"])}</a>
        <p class="detail-community__placeholder">Placeholder &mdash; live community URL not supplied.</p>
      </div>
      <nav class="detail-toc" aria-label="On this page">
        <p class="detail-toc__title">On this page</p>
        <ul>{toc_html}</ul>
      </nav>
    </aside>
  </div>

  <div class="detail-cta">
    <div>
      <p class="detail-cta__title">Ready to open {esc(e["name"])}?</p>
      <p class="detail-cta__copy">{esc(e["eligibilityShort"])}</p>
    </div>
    {cta_primary}
  </div>

  <section class="detail-related">
    <div class="section-heading-row">
      <div><h2>Related {esc(e['kind'])}s</h2></div>
      <div class="heading-aside"><p>More {esc(e['kind'])}s in {esc(e['category'])}.</p><a class="arrow-link " href="{back}?category={esc(e['categoryKey'])}">See all <span>&rarr;</span></a></div>
    </div>
    <div class="detail-related-grid">{rel_html}</div>
  </section>
</div>
</main>"""
    return page(f"{e['name']} — {BRAND}", e["description"], body, e["path"], extra_css="detail.css")


# ------------------------------------------------------------------- main ----

def main():
    cards = load(os.path.join("data", "imported", "credit-cards.json"))
    progs = {p["slug"]: p for p in load_dir(os.path.join("data", "programs"))}
    offers_raw = load_dir(os.path.join("data", "offers"))

    VALID_DEAL_SLUGS.clear()
    VALID_DEAL_SLUGS.update(c["page"].split("/")[-1] for c in cards)
    VALID_OFFER_SLUGS.clear()
    VALID_OFFER_SLUGS.update(o["slug"] for o in offers_raw)

    deals = normalize_deals(cards, progs)
    offers = normalize_offers(offers_raw)
    mark_featured(deals, 3)
    mark_featured(offers, 3)

    write("index.html", home(deals, offers))
    write("deals/index.html", catalog("deal", deals, "/deals/"))
    write("offers/index.html", catalog("offer", offers, "/offers/"))
    write("categories/index.html", categories_page(deals, offers))
    write("about/index.html", about_page(deals, offers))
    write("community/index.html", community_page())

    for e in deals:
        rel = [d for d in deals if d["categoryKey"] == e["categoryKey"] and d["slug"] != e["slug"]][:3]
        write(f"deals/{e['slug']}/index.html", detail_page(e, rel))
    for e in offers:
        rel = [o for o in offers if o["categoryKey"] == e["categoryKey"] and o["slug"] != e["slug"]][:3]
        write(f"offers/{e['slug']}/index.html", detail_page(e, rel))

    write("credits/index.html", redirect("/deals/"))
    write("products/index.html", redirect("/offers/"))
    write("contact/index.html", redirect("/community/"))
    for e in offers:
        write(f"products/{e['slug']}/index.html", redirect(f"/offers/{e['slug']}/"))

    write("assets/data/deals.js", "window.DEALS_DATA = " + json.dumps(deals, ensure_ascii=False, indent=1) + ";\n")
    write("assets/data/offers.js", "window.OFFERS_DATA = " + json.dumps(offers, ensure_ascii=False, indent=1) + ";\n")

    print(f"deals={len(deals)} offers={len(offers)} featured_deals={sum(1 for d in deals if d['featured'])}")


if __name__ == "__main__":
    main()
