#!/usr/bin/env python3
"""
chassis/build.py — assemble the static site.

Reads:
  design/tokens.json        theme source (palette, type, spacing, radii, motion)
  chassis/…                 layout, components, containers, assets
  site content/…            brand + all visitor-facing copy
  asset content/…           entries, via sources.json (file or api)

Writes:
  dist/                     the static site (servable as-is)

Nothing here hardcodes copy or entries: change design/ for the theme,
site content/ for words, asset content/ for entries.
"""
from __future__ import annotations

import html
import json
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sources  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DESIGN = ROOT / "design"
CHASSIS = ROOT / "chassis"
CONTENT = ROOT / "site content"
ASSET = ROOT / "asset content"
DIST = ROOT / "dist"
OUT = ROOT / ".dist-tmp"   # built here, then swapped into dist/

COMMUNITY_FALLBACK = "https://chat.whatsapp.com/REPLACE_WITH_COMMUNITY_LINK"

CATEGORIES = {
    "cloud":    ("Cloud & infra",   "Compute, storage, deployment, and infrastructure deals.", "cloud"),
    "ai":       ("AI & data",       "Model usage, GPU time, evaluation, and data tools.",       "ai"),
    "devtools": ("Developer tools", "Source control, CI/CD, security, and product tools.",      "devtools"),
    "growth":   ("Growth & ops",    "Analytics, activation, and go-to-market tooling.",         "growth"),
    "bundle":   ("Bundles",         "Combined multi-provider credit bundles.",                 "cloud"),
}
CAT_TONE = {"cloud": "cloud", "ai": "ai", "devtools": "devtools",
            "growth": "growth", "bundle": "cloud"}
CAT_KEY = {"cloud": "cloud", "ai": "ai", "devtools": "devtools",
           "dev tools": "devtools", "growth": "growth",
           "bundle": "bundle", "bundles": "bundle"}

SECTION_IDS = ["overview", "whats-included", "eligibility", "how-to-apply", "tips", "faq"]


def esc(s):
    return html.escape(str(s if s is not None else ""), quote=True)


def kebab(s):
    """accentDeep -> accent-deep, ink2 -> ink-2, muted -> muted."""
    s = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "-", str(s))
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


# ------------------------------------------------------------- theme --------

def build_theme(tokens: dict) -> str:
    out = [f"@import url('{tokens['fontImport']}');", ":root {"]
    out.append("  /* palette */")
    for k, v in tokens.get("color", {}).items():
        out.append(f"  --{kebab(k)}: {v};")
    out.append("  /* type */")
    for k, v in tokens.get("font", {}).items():
        out.append(f"  --font-{kebab(k)}: {v};")
    out.append("  /* spacing */")
    for k, v in tokens.get("space", {}).items():
        out.append(f"  --space-{k}: {v};")
    out.append("  /* radii */")
    for k, v in tokens.get("radius", {}).items():
        out.append(f"  --radius-{k}: {v};")
    out.append("  /* layout */")
    for k, v in tokens.get("layout", {}).items():
        out.append(f"  --{kebab(k)}: {v};")
    out.append("  /* elevation */")
    for k, v in tokens.get("shadow", {}).items():
        out.append(f"  --shadow-{kebab(k)}: {v};")
    out.append("  /* motion */")
    for k, v in tokens.get("motion", {}).items():
        out.append(f"  --motion-{kebab(k)}: {v};")
    out.append("  /* semantic aliases used by the detail styles */")
    for alias, ref in {
        "--accent": "var(--orange)",
        "--radius": "var(--radius-16)",
        "--body": "var(--font-body)",
        "--display": "var(--font-display)",
        "--color-bg": "var(--paper)",
        "--color-surface": "var(--soft)",
        "--color-border": "var(--line)",
        "--color-text": "var(--ink)",
        "--color-text-muted": "var(--muted)",
        "--color-text-subtle": "#707070",
        "--color-accent": "var(--orange)",
        "--color-accent-hover": "var(--accent-hover)",
        "--color-success": "var(--green)",
        "--color-link": "var(--blue)",
        "--font-sans": "var(--body)",
        "--font-display": "var(--display)",
        "--container": "var(--max)",
    }.items():
        out.append(f"  {alias}: {ref};")
    out.append("}")
    return "\n".join(out) + "\n"


# ------------------------------------------------------- content rules ------

LOCAL_PATH_MAP = None  # set in main


def local_path(path: str) -> str:
    """Map a reference-site path onto this site's routes."""
    p = path.split("#")[0].split("?")[0]
    q = ("?" + path.split("?", 1)[1]) if "?" in path else ""
    if p in ("", "/"):
        return "/" + q
    if p == "/credits":
        return "/deals/" + q
    if p.startswith("/credits/"):
        slug = p[len("/credits/"):].strip("/")
        return (f"/deals/{slug}/" if slug in LOCAL_PATH_MAP["deals"] else "/deals/") + q
    if p == "/products":
        return "/offers/" + q
    if p.startswith("/products/"):
        slug = p[len("/products/"):].strip("/")
        return (f"/offers/{slug}/" if slug in LOCAL_PATH_MAP["offers"] else "/offers/") + q
    if p == "/contact":
        return "/community/"
    if p == "/categories":
        return "/categories/"
    if p.startswith(("/deals/", "/offers/", "/about", "/community")):
        return path
    return "/"


def fix_ref_links(s: str) -> str:
    def repl(m):
        text, url = m.group(1), m.group(2)
        if not re.match(r"^https?://(?:www\.)?startupcredits\.dev(?:/|$)", url):
            return m.group(0)
        path = re.sub(r"^https?://(?:www\.)?startupcredits\.dev", "", url) or "/"
        return f"[{text}]({local_path(path)})"
    return re.sub(r"\[([^\]]+)\]\(([^)]+)\)", repl, s or "")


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


def scrub_brand(s):
    return re.sub(r"Startup\s*Credits?", "Siterip", s or "")


def neutralize(s):
    s = scrub_brand(s)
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


# ------------------------------------------------------------ records -------

def clean_card(r, kind):
    key = str(r.get("categoryKey") or r.get("category") or "cloud").strip().lower()
    key = CAT_KEY.get(key, "cloud")
    name = neutralize(scrub_brand(r.get("provider", "")))
    return {
        "kind": kind,
        "slug": r.get("slug", ""),
        "provider": name,
        "name": r.get("name", ""),
        "value": r.get("value", ""),
        "valueLabel": r.get("valueLabel", "in credits" if kind == "deal" else "face value"),
        "categoryKey": key,
        "category": CATEGORIES.get(key, (r.get("category", key), "", "cloud"))[0],
        "duration": r.get("duration", ""),
        "description": neutralize(r.get("description", "")),
        "tags": [scrub_brand(t) for t in (r.get("tags") or [])],
        "status": r.get("status", "placeholder"),
        "verified": bool(r.get("verified", r.get("status") == "verified")),
        "featured": bool(r.get("featured", False)),
        "tone": CAT_TONE.get(key, "devtools"),
        "sourceUrl": r.get("sourceUrl", ""),
        "logo": r.get("logo", ""),
        "brand": r.get("brand", "#131313"),
    }


def clean_detail(r, card):
    key = card["categoryKey"]
    secs = []
    for s in (r.get("sections") or []):
        secs.append({
            "num": s.get("num", ""),
            "title": neutralize(s.get("title", "")),
            "heading": neutralize(s.get("heading", "")),
            "body": neutralize(fix_ref_links(s.get("body", ""))),
        })
    faq = [{"q": neutralize(q.get("q", "")), "a": neutralize(fix_ref_links(q.get("a", "")))}
           for q in (r.get("faq") or [])]
    if faq and not any(s["title"].strip().lower() == "faq" for s in secs):
        secs.append({"num": f"{len(secs) + 1:02d}", "title": "FAQ",
                     "heading": "Common questions", "body": ""})
    return {
        **card,
        "eligibility": neutralize(r.get("eligibility", "")),
        "sections": secs,
        "faq": faq,
        "communityCta": r.get("communityCta", "Join the WhatsApp community"),
        "communityLink": r.get("communityLink", COMMUNITY_FALLBACK),
        "path": f"/{'deals' if card['kind'] == 'deal' else 'offers'}/{card['slug']}/",
    }


# ----------------------------------------------------------- templates ------

def read(p):
    return Path(p).read_text(encoding="utf-8")


def render(template, vars_):
    out = template
    for k, v in vars_.items():
        out = out.replace("{{" + k + "}}", str(v))
    return out


def fill(text, mapping):
    """Single-brace substitution for content.json copy ({kind}, {year}, …)."""
    out = str(text)
    for k, v in mapping.items():
        out = out.replace("{" + k + "}", str(v))
    return out


def write(path: Path, content: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def component(name, vars_):
    return render(read(CHASSIS / "components" / name), vars_)


def container(name, vars_):
    return render(read(CHASSIS / "containers" / name), vars_)


def brand_block(b):
    return f'<a class="logo" href="/" aria-label="{esc(b["name"])} home">' \
           f'<span class="logo-word">{esc(b["logo_top"])}<span>{esc(b["logo_bottom"])}</span></span></a>'


def header_html(content, brand, active):
    nav = "".join(
        f'<a href="{esc(l["href"])}"{(" class=\"active\"" if l["href"] == active else "")}>'
        f'{esc(l["label"])}</a>' for l in content["nav"])
    return component("header.html", {
        "brand": esc(brand["name"]),
        "brand_top": esc(brand["logo_top"]), "brand_bottom": esc(brand["logo_bottom"]),
        "nav": nav, "community_href": esc(content["community_href"]),
        "community_label": esc(content["community_label"]),
    })


def footer_html(content, brand, year):
    f = content["footer"]
    bl = "".join(f'<a href="{esc(l["href"])}">{esc(l["label"])}</a>' for l in f["browse_links"])
    cl = "".join(
        f'<a href="{esc(l["href"])}"{(" target=\"_blank\" rel=\"noreferrer\"" if l.get("external") else "")}>'
        f'{esc(l["label"])}</a>' for l in f["community_links"])
    lg = "".join(f'<a href="{esc(l["href"])}">{esc(l["label"])}</a>' for l in f["legal_links"])
    return component("footer.html", {
        "brand": esc(brand["name"]), "brand_top": esc(brand["logo_top"]),
        "brand_bottom": esc(brand["logo_bottom"]),
        "tagline": esc(brand["tagline"]),
        "browse_label": esc(f["browse_label"]), "browse_links": bl,
        "community_label": esc(f.get("community_label", "Community")), "community_links": cl,
        "copyright": esc(fill(f["copyright"], {"year": year, "name": brand["name"], "domain": brand["domain"]})),
        "motto": esc(brand["motto"]), "legal_links": lg,
    })


def card_html(c):
    status_icon = "&#10003;" if c["verified"] else "&#9679;"
    status_label = "Verified" if c["verified"] else "Placeholder"
    if c.get("logo"):
        logo_mark = f'<img src="/assets/icons/{esc(c["logo"])}.svg" alt="" width="34" height="34">'
    else:
        logo_mark = f'<span class="offer-logo">{esc(c["name"][:1] or "?")}</span>'
    return component("card.html", {
        "slug": esc(c["slug"]), "tone": esc(c["tone"]), "logo_mark": logo_mark,
        "cover_spec": esc(f'{c["value"]} · {c["duration"]}'),
        "initial": esc(c["name"][:1] or "?"),
        "provider": esc(c["provider"]),
        "featured": f'<span class="featured-chip">{esc(c["category"])}</span>' if c["featured"] else "",
        "name": esc(c["name"]), "description": esc(c["description"]),
        "value": esc(c["value"]), "value_label": esc(c["valueLabel"]),
        "category": esc(c["category"]), "duration": esc(c["duration"]),
        "status_icon": status_icon, "status_label": status_label,
        "path": esc(c["path"]), "kind": "deal" if c["kind"] == "deal" else "offer",
    })


def faq_html(items):
    out = []
    for i, it in enumerate(items):
        open_ = i == 0
        out.append(component("faq.html", {
            "open_class": " open" if open_ else "",
            "aria_expanded": "true" if open_ else "false",
            "question": esc(it["q"]), "answer": esc(it["a"]),
            "icon": "&minus;" if open_ else "+",
        }))
    return "".join(out)


def category_cards(deals, offers):
    counts = {}
    for e in deals + offers:
        counts[e["categoryKey"]] = counts.get(e["categoryKey"], 0) + 1
    out = []
    for key, (name, blurb, tone) in CATEGORIES.items():
        if key not in counts:
            continue
        n = counts[key]
        out.append(
            f'<a class="category-card {esc(tone)}" href="/deals/?category={esc(key)}">'
            f'<h3>{esc(name)}</h3><p>{esc(blurb)}</p>'
            f'<span class="category-count">{n} {"deal" if n == 1 else "deals"}<span>&#8599;</span></span></a>')
    return "".join(out), len(counts)


def logo_mark(e, size):
    if e.get("logo"):
        return f'<img src="/assets/icons/{esc(e["logo"])}.svg" alt="" width="{size}" height="{size}">'
    return (f'<span class="logo-mono" style="font-size:{max(14, int(size * 0.45))}px">'
            f'{esc((e.get("name") or "?")[:1])}</span>')


def parse_page_md(path):
    """Page body format:

    lead paragraph
    body paragraphs
    ## Principles
    ### 01 · Title
    paragraph
    ## Data note
    paragraph
    """
    lead, body, blocks = "", [], []
    cur_block, cur_item, mode = None, None, "lead"
    for raw in read(path).split("\n"):
        line = raw.strip()
        if not line:
            continue
        if line.startswith("### "):
            if cur_block is None:
                cur_block = {"heading": "", "items": [], "body": []}
                blocks.append(cur_block)
            cur_item = {"title": line[4:].strip(), "body": []}
            cur_block["items"].append(cur_item)
            mode = "item"
            continue
        if line.startswith("## "):
            cur_block = {"heading": line[3:].strip(), "items": [], "body": []}
            blocks.append(cur_block)
            cur_item = None
            mode = "block"
            continue
        if mode == "lead" and not lead:
            lead = line
        elif cur_item is not None:
            cur_item["body"].append(line)
        elif cur_block is not None:
            cur_block["body"].append(line)
        else:
            body.append(line)
    return lead, body, blocks


def page_html(content, brand, cfg, active, year):
    lead, body, blocks = parse_page_md(CONTENT / cfg["file"])
    lead_paras = "".join(f"<p>{esc(p)}</p>" for p in body)
    item_blocks = [b for b in blocks if b["items"]]
    band_block = next((b for b in blocks if not b["items"] and b["body"]), None)

    if cfg.get("aside") == "principles":
        aside = "".join(
            f'<div><span>{i + 1:02d}</span><b>{esc(it["title"].split("·")[-1].strip())}</b>'
            f'<p>{esc(" ".join(it["body"]))}</p></div>'
            for b in item_blocks for i, it in enumerate(b["items"]))
        aside_class, grid_class, wrapper = "principles", "simple-grid", ""
    else:
        items = item_blocks[0]["items"] if item_blocks else []
        heading = items[0]["title"] if items else "Join the WhatsApp community."
        para = " ".join(items[0]["body"]) if items else ""
        action = items[1]["title"] if len(items) > 1 else "Open WhatsApp"
        aside = (f'<span>&#8599;</span><h3>{esc(heading)}</h3><p>{esc(para)}</p>'
                 f'<a class="button button-primary" href="{esc(content["community_href"])}" '
                 f'target="_blank" rel="noreferrer">{esc(action)} <span>&#8599;</span></a>')
        aside_class, grid_class, wrapper = "contact-success", "contact-layout", "contact-page"

    band_html = (f'<div class="about-band"><span>{esc(band_block["heading"])}</span>'
                 f'<p>{esc(" ".join(band_block["body"]))}</p></div>') if band_block else ""
    return container("page.html", {
        "wrapper_class": wrapper, "grid_class": grid_class, "aside_class": aside_class,
        "eyebrow": esc(cfg["eyebrow"]), "title": cfg["title"],
        "lead": esc(lead), "lead_paragraphs": lead_paras,
        "aside": aside, "band": band_html,
    })


# ------------------------------------------------------------------ main -----

def main():
    year = 2026
    tokens = json.loads(read(DESIGN / "tokens.json"))
    brand = json.loads(read(CONTENT / "brand.json"))
    content = json.loads(read(CONTENT / "content.json"))

    slots = sources.load_all(ASSET)
    cards_fetch = {k: f for k, f in (slots.get("cards") or {}).items() if f}
    detail_fetch = {k: f for k, f in (slots.get("detail") or {}).items() if f}

    raw_cards = {k: f() for k, f in cards_fetch.items()}
    deals_raw = raw_cards.get("deals", [])
    offers_raw = raw_cards.get("offers", [])

    global LOCAL_PATH_MAP
    LOCAL_PATH_MAP = {"deals": {r.get("slug") for r in deals_raw},
                      "offers": {r.get("slug") for r in offers_raw}}

    deals_cards = [clean_card(r, "deal") for r in deals_raw]
    offers_cards = [clean_card(r, "offer") for r in offers_raw]

    def with_detail(cards, kind):
        fetch = detail_fetch.get(kind)
        out, missing = [], []
        for c in cards:
            rec = None
            if fetch:
                try:
                    rec = fetch(c["slug"])
                except sources.SourceError as e:
                    print(f"  ! {e}")
            if rec is None:
                missing.append(c["slug"])
                continue
            out.append(clean_detail(rec, c))
        for s in missing:
            print(f"  ! no detail record for {kind} '{s}' — skipped")
        return out

    deals = with_detail(deals_cards, "deals")
    offers = with_detail(offers_cards, "offers")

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

    mark_featured(deals)
    mark_featured(offers)

    # ---- dist assets ----
    if OUT.exists():
        shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir(parents=True, exist_ok=True)
    shutil.copytree(CHASSIS / "assets", OUT / "assets")
    write(OUT / "assets" / "theme.css", build_theme(tokens))

    def page(title, desc, body, active, extra_css=""):
        return render(read(CHASSIS / "layout.html"), {
            "title": esc(title), "description": esc(desc),
            "canonical": f"https://{brand['domain']}{active}",
            "extra_css": (f'<link rel="stylesheet" href="/assets/{extra_css}">' if extra_css else ""),
            "header": header_html(content, brand, active),
            "body": body, "footer": footer_html(content, brand, year),
        })

    # ---- home ----
    cats, ncat = category_cards(deals, offers)
    counts = {"deals": str(len(deals)), "offers": str(len(offers)),
              "categories": str(ncat),
              "providers": str(len({e['provider'] for e in deals + offers }))}
    metrics = "".join(
        f'<div class="metric"><strong>{fill(m["value"], counts)}</strong>'
        f'<span>{esc(m["label"])}</span></div>' for m in content["metrics"])
    h = content["hero"]
    home_body = container("home.html", {
        "hero_eyebrow": esc(h["eyebrow"]), "hero_title": h["title"], "hero_lede": esc(h["lede"]),
        "hero_primary": esc(h["primary"]), "hero_primary_href": esc(h["primary_href"]),
        "hero_secondary": esc(h["secondary"]), "hero_secondary_href": esc(h["secondary_href"]),
        "hero_status": (f"{len(deals)} deals"
                        + (f" · {len(offers)} offers" if offers else "")
                        + " · reviewed against provider pages"),
        "provider_strip": (
            f'<section class="provider-strip"><div class="section-shell provider-inner">'
            f'<p>{esc(content["provider_strip"]["label"])}</p><div class="provider-list">'
            + "".join(f'<img src="/assets/icons/{esc(d["logo"])}.svg" alt="{esc(d["provider"])}" loading="lazy">'
                      for d in {d["provider"]: d for d in deals if d.get("logo")}.values())
            + "</div></div></section>"),
        "featured_kicker": esc(content["featured"]["kicker"]),
        "featured_title": content["featured"]["title"],
        "featured_lede": esc(content["featured"]["lede"]),
        "featured_more": esc(content["featured"]["more"]),
        "featured_more_href": esc(content["featured"]["more_href"]),
        "featured_cards": "".join(card_html(d) for d in deals if d["featured"]),
        "categories_kicker": esc(content["categories"]["kicker"]),
        "categories_title": content["categories"]["title"],
        "categories_lede": esc(content["categories"]["lede"]),
        "categories_more": esc(content["categories"]["more"]),
        "categories_more_href": esc(content["categories"]["more_href"]),
        "category_cards": cats,
        "metrics": metrics,
        "faq_kicker": esc(content["faq"]["kicker"]), "faq_title": content["faq"]["title"],
        "faq_lede": esc(content["faq"]["lede"]), "faq_items": faq_html(content["faq"]["items"]),
    })
    write(OUT / "index.html", page(f"{brand['name']} — Deals, offers and credits in one directory",
                                    h["lede"], home_body, "/"))

    # ---- catalogs ----
    for kind, entries, active in (("deals", deals, "/deals/"), ("offers", offers, "/offers/")):
        label = "Deals" if kind == "deals" else "Offers"
        cats_filter = "".join(
            f'<button data-cat="{esc(k)}">{esc(v[0])}</button>'
            for k, v in CATEGORIES.items() if any(e["categoryKey"] == k for e in entries))
        body = container("catalog.html", {
            "hero_eyebrow": fill(content["catalog"]["hero_eyebrow"], {"kind": label.lower()}),
            "hero_title": fill(content["catalog"]["hero_title"], {"label": label}),
            "hero_lede": esc(fill(content["catalog"]["hero_lede_deals" if kind == "deals" else "hero_lede_offers"],
                                  {"label": label})),
            "search_placeholder": fill(content["catalog"]["search_placeholder"], {"kind": label.lower()}),
            "filters": f'<button class="selected" data-cat="all">All {label.lower()}</button>' + cats_filter,
            "count": len(entries),
            "results_label": fill(content["catalog"]["results_label"],
                                  {"kind": "deal" if kind == "deals" else "offer"}),
            "empty_title": esc(content["catalog"]["empty_title"]),
            "empty_body": esc(content["catalog"]["empty_body"]),
            "kind": kind,
            "data_json": json.dumps(entries, ensure_ascii=False),
        })
        write(OUT / kind / "index.html",
              page(f"{label} — {brand['name']}", f"{label} worth opening.", body, active))

    # ---- categories ----
    body = container("categories.html", {
        "eyebrow": "Categories",
        "title": "Every category,<br><em>one place.</em>",
        "lead": f"{len(deals)} deals and {len(offers)} offers across {ncat} categories. "
                f"Pick a category to filter the directory.",
        "cards": cats,
    })
    write(OUT / "categories" / "index.html",
          page(f"Categories — {brand['name']}", "Browse deals and offers by category.", body, "/categories/"))

    # ---- static pages ----
    for key, active in (("about", "/about/"), ("community", "/community/")):
        cfg = dict(content["static_pages"][key])
        cfg["aside"] = "principles" if key == "about" else "card"
        body = page_html(content, brand, cfg, active, year)
        write(OUT / key / "index.html",
              page(f"{key.capitalize()} — {brand['name']}", cfg["eyebrow"], body, active))

    # ---- detail pages ----
    d = content["detail"]
    for entries in (deals, offers):
        for e in entries:
            rel = [x for x in entries if x["categoryKey"] == e["categoryKey"] and x["slug"] != e["slug"]][:3]
            bc = "All deals" if e["kind"] == "deal" else "All offers"
            back = "/deals/" if e["kind"] == "deal" else "/offers/"
            toc = "".join(
                f'<li><a href="#{SECTION_IDS[i] if i < len(SECTION_IDS) else "s-" + str(i)}">'
                f'<span>{esc(s["num"])}</span>{esc(s["title"])}</a></li>'
                for i, s in enumerate(e["sections"]))
            secs_html = []
            for i, s in enumerate(e["sections"]):
                sid = SECTION_IDS[i] if i < len(SECTION_IDS) else f"s-{i}"
                is_faq = s["title"].strip().lower() == "faq"
                title = "Common questions" if is_faq else esc(s["heading"] or s["title"])
                if is_faq:
                    inner = '<div class="detail-faq">' + "".join(
                        f'<details class="detail-faq-item"{(" open" if n == 0 else "")}>'
                        f'<summary>{esc(q["q"])}</summary><p>{esc(q["a"])}</p></details>'
                        for n, q in enumerate(e["faq"])) + "</div>"
                else:
                    inner = md_block(s["body"])
                secs_html.append(
                    f'<section id="{sid}" class="detail-section{" detail-section--checks" if i == 1 else ""}">'
                    f'<span class="detail-section__eyebrow">{esc(s["num"])} &mdash; {esc(s["title"])}</span>'
                    f'<h2 class="detail-section__title">{title}</h2>{inner}</section>')
            facts = "".join([
                f'<li><span class="detail-facts__lbl">Value</span><span class="detail-facts__val">{esc(e["value"])}</span></li>',
                f'<li><span class="detail-facts__lbl">Category</span><span class="detail-facts__val">{esc(e["category"])}</span></li>',
                f'<li><span class="detail-facts__lbl">Duration</span><span class="detail-facts__val">{esc(e["duration"])}</span></li>',
                f'<li><span class="detail-facts__lbl">Status</span><span class="detail-facts__val">{"Verified" if e["verified"] else "Placeholder"}</span></li>',
                f'<li><span class="detail-facts__lbl">Type</span><span class="detail-facts__val">{esc(e["kind"].capitalize())}</span></li>',
            ])
            if e["kind"] == "deal" and e["sourceUrl"]:
                cta = (f'<a class="button button-primary" href="{esc(e["sourceUrl"])}" target="_blank" '
                       f'rel="noopener">Apply on {esc(e["provider"])} &rarr;</a>')
            else:
                cta = (f'<a class="button button-primary" href="{esc(e["communityLink"])}" target="_blank" '
                       f'rel="noreferrer">{esc(e["communityCta"])}</a>')
            body = container("detail.html", {
                "brand_color": esc(e["brand"]),
                "breadcrumb": component("breadcrumb.html", {"items":
                    f'<a href="/">Home</a> <span>/</span> <a href="{back}">{bc}</a> <span>/</span> '
                    f'<span>{esc(e["name"])}</span>'}),
                "logo": logo_mark(e, 44), "logo_small": logo_mark(e, 22),
                "value": esc(e["value"]), "value_label": esc(e["valueLabel"]),
                "provider": esc(e["provider"]), "name": esc(e["name"]),
                "description": esc(e["description"]),
                "badges": component("badges.html", {
                    "kind_label": esc(e["kind"].capitalize()),
                    "status_class": "entry-tag--verified" if e["verified"] else "entry-tag--placeholder",
                    "status_label": "Verified" if e["verified"] else "Placeholder"}),
                "tags": "".join(f'<span class="entry-tag">{esc(t)}</span>' for t in e["tags"]),
                "cta_primary": cta, "back_href": back, "back_label": bc,
                "facts": facts, "sections": "\n".join(secs_html),
                "apply_note": esc(d["apply_note"]),
                "community_cta": esc(e["communityCta"]), "community_copy": esc(content["community_copy"]),
                "path": esc(e["path"]), "community_href": esc(e["communityLink"]),
                "community_placeholder": esc(content["community_placeholder"]),
                "toc": toc,
                "cta_title": f"Ready to open {esc(e['name'])}?",
                "cta_copy": esc(e["eligibility"][:220] or d["apply_note"]),
                "related_title": f"Related {e['kind']}s",
                "related_lede": f"More {e['kind']}s in {e['category']}.",
                "related_more_href": f"{back}?category={e['categoryKey']}",
                "related_more": "See all",
                "related_cards": "".join(
                    f'<a class="related-card" href="{esc(r["path"])}"><h3>{esc(r["name"])}</h3>'
                    f'<p>{esc(r["value"])} &middot; {esc(r["duration"])}</p></a>' for r in rel),
            })
            write(OUT / ("deals" if e["kind"] == "deal" else "offers") / e["slug"] / "index.html",
                  page(f"{e['name']} — {brand['name']}", e["description"], body, e["path"],
                       extra_css="detail.css"))

    # ---- aliases ----
    write(OUT / "credits" / "index.html", f'<meta http-equiv="refresh" content="0; url=/deals/">')
    write(OUT / "products" / "index.html", f'<meta http-equiv="refresh" content="0; url=/offers/">')
    write(OUT / "contact" / "index.html", f'<meta http-equiv="refresh" content="0; url=/community/">')
    for e in offers:
        write(OUT / "products" / e["slug"] / "index.html",
              f'<meta http-equiv="refresh" content="0; url={e["path"]}">')

    # swap into place (tolerates a server already holding dist/)
    try:
        if DIST.exists():
            shutil.rmtree(DIST, ignore_errors=True)
        OUT.rename(DIST)
    except OSError:
        DIST.mkdir(parents=True, exist_ok=True)
        shutil.copytree(OUT, DIST, dirs_exist_ok=True)
        shutil.rmtree(OUT, ignore_errors=True)
        print("  (dist/ was locked — files copied in place; restart any server to see them)")
    print(f"dist ready: deals={len(deals)} offers={len(offers)} -> {DIST}")


if __name__ == "__main__":
    main()
