#!/usr/bin/env python3
"""Siterip v2 build — assembles design/ + chassis/ + site content/ + asset content/ into dist/.

Layer contract (see README.md):
  design/tokens.json   theme source of truth
  chassis/             structure + components + build
  site content/        every visitor-facing string
  asset content/       normalized deal/offer records (append-only)
"""
import html
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DESIGN = ROOT / "design"
CHASSIS = ROOT / "chassis"
CONTENT = ROOT / "site content"
ASSETS = ROOT / "asset content"
DIST = ROOT / "dist"
STAGING_DIST = ROOT / "dist-staging"

# `--staging` renders the approval view: approved records + pending blocks from
# asset content/staging/, written to dist-staging/ so production is untouched.
STAGING = "--staging" in sys.argv
OUT = STAGING_DIST if STAGING else DIST

CATEGORIES = {
    "cloud":    ("Cloud & infra",   "Compute, storage, deployment, and infrastructure deals."),
    "ai":       ("AI & data",       "Model usage, GPU time, evaluation, and data tools."),
    "devtools": ("Developer tools", "Source control, CI/CD, security, and product tools."),
    "growth":   ("Growth & ops",    "Analytics, activation, and go-to-market tooling."),
    "bundle":   ("Bundles",         "Combined multi-provider credit bundles."),
}
FEATURED_CATEGORY = "cloud"


def esc(s):
    return html.escape("" if s is None else str(s), quote=True)


def md(text):
    """Minimal markdown for record bodies: escape, then bold + italic. No links invented."""
    t = esc(text or "")
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    t = re.sub(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)", r"<em>\1</em>", t)
    return t


def fill(text, mapping):
    """Single-brace substitution for copy. Unknown braces are left alone."""
    if not isinstance(text, str):
        return text
    return re.sub(r"\{([a-zA-Z_][a-zA-Z0-9_]*)\}",
                  lambda m: str(mapping.get(m.group(1), m.group(0))), text)


def kebab(s):
    s = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "-", str(s))
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def load_json(path, default=None):
    if not path.exists():
        return {} if default is None else default
    return json.loads(path.read_text(encoding="utf-8"))


# ------------------------------------------------------------- theme --------
def build_theme(tokens):
    c = tokens["color"]
    f = tokens["font"]
    t = tokens["type"]
    s = tokens["space"]
    r = tokens["radius"]
    l = tokens["layout"]
    sh = tokens["shadow"]
    m = tokens["motion"]

    out = [":root{"]
    for k, v in c.items():
        out.append(f"  --{kebab(k)}:{v};")
    out.append(f"  --font-display:{f['display']};")
    out.append(f"  --font-body:{f['body']};")
    out.append(f"  --logo-size:{t['logo']['size']};")
    out.append(f"  --nav-size:{t['nav']['size']};")
    out.append(f"  --hero-size:{t['hero']['size']};")
    out.append(f"  --section-size:{t['section']['size']};")
    out.append(f"  --detail-size:{t['detail']['size']};")
    out.append(f"  --max:{l['max']};")
    out.append(f"  --gutter:{l['gutter']};")
    out.append(f"  --header-height:{l['headerHeight']};")
    out.append(f"  --header-height-mobile:{l['headerHeightMobile']};")
    for k, v in r.items():
        out.append(f"  --radius-{k}:{v};")
    for k, v in s.items():
        out.append(f"  --{kebab(k)}-pad:{v};")
    out.append(f"  --section-pad-b:{s['sectionBottom']};")
    out.append(f"  --hero-pad:{s['hero']};")
    out.append(f"  --compact-pad:{s['compact']};")
    out.append(f"  --detail-pad:{s['detail']};")
    out.append(f"  --shadow-card:{sh['card']};")
    out.append(f"  --hover:{sh['hover']};")
    out.append(f"  --motion-fast:{m['fast']};")
    out.append(f"  --motion-base:{m['base']};")
    out.append(f"  --warning:#b25c00;")
    out.append(f"  --placeholder-bg:#fff4e5;")
    out.append(f"  --placeholder-border:#e8b477;")
    out.append("}")
    out.append("*{box-sizing:border-box}")
    out.append("html{scroll-behavior:smooth}")
    out.append("body{margin:0;background:var(--surface);color:var(--on-surface);"
               "font-family:var(--font-body);font-size:14px;line-height:20px;"
               "-webkit-font-smoothing:antialiased;-webkit-text-size-adjust:100%}")
    out.append("button,input,textarea{font:inherit;color:inherit}")
    out.append("button{border:0;background:none;cursor:pointer;padding:0}")
    out.append("a{color:inherit;text-decoration:none}")
    out.append("img{max-width:100%}")
    out.append("@media (max-width:650px){"
               ":root{--logo-size:%s;--nav-size:%s;--hero-size:%s;--section-size:%s;--detail-size:%s}}"
               % (t["logo"]["sizeMobile"], t["nav"]["sizeMobile"], t["hero"]["sizeMobile"],
                  t["section"]["sizeMobile"], t["detail"]["sizeMobile"]))
    return "\n".join(out) + "\n"


# ----------------------------------------------------------- templating -----
def component(name, slots):
    return _render(CHASSIS / "components" / name, slots)


def container(name, slots):
    return _render(CHASSIS / "containers" / name, slots)


def _render(path, slots):
    t = path.read_text(encoding="utf-8")
    return re.sub(r"\{\{([a-zA-Z_][a-zA-Z0-9_]*)\}\}",
                  lambda m: str(slots.get(m.group(1), m.group(0))), t)


def page(title, description, body, slots, extra_head=""):
    return _render(CHASSIS / "layout.html", {
        "title": esc(title), "description": esc(description),
        "fontImport": slots["fontImport"],
        "header": component("header.html", slots),
        "footer": component("footer.html", slots),
        "body": body, "extra_head": extra_head,
    })


# -------------------------------------------------------------- records -----
def load_entries(kind):
    index = load_json(ASSETS / f"{kind}.json", [])
    entries = []
    for row in index:
        detail = load_json(ASSETS / kind / f"{row['slug']}.json", {})
        merged = {**detail, **{k: v for k, v in row.items() if v not in (None, "")}}
        entries.append(normalize(merged, kind))
    return entries


def normalize(r, kind):
    key = r.get("categoryKey") or r.get("category") or "cloud"
    name, blurb = CATEGORIES.get(key, (str(key).title(), ""))
    return {
        "kind": kind,
        "slug": r["slug"],
        "path": f"/{kind}/{r['slug']}/",
        "provider": r.get("provider") or "Unknown provider",
        "name": r.get("name") or r["slug"].replace("-", " ").title(),
        "headline": r.get("headline") or r.get("description") or "",
        "value": r.get("value") or "Not specified",
        "valueLabel": r.get("valueLabel") or "",
        "categoryKey": key,
        "category": r.get("categoryLabel") or name,
        "categoryBlurb": blurb,
        "duration": r.get("duration") or "Not specified",
        "description": r.get("description") or "",
        "tags": r.get("tags") or [],
        "status": r.get("status") or "placeholder",
        "verified": bool(r.get("verified")),
        "featured": bool(r.get("featured")),
        "sourceUrl": r.get("sourceUrl") or r.get("applyUrl") or "#",
        "logo": r.get("logo"),
        "brand": r.get("brand"),
        "eligibility": r.get("eligibility") or "",
        "sections": r.get("sections") or [],
        "faq": r.get("faq") or [],
    }


def load_staged():
    """Pending blocks from asset content/staging/<bucket>/, each with its review state."""
    out = []
    d = ASSETS / "staging"
    if not d.exists():
        return out
    for sub in sorted(p for p in d.iterdir() if p.is_dir()):
        kind = sub.name
        for f in sorted(sub.glob("*.json")):
            if f.name.endswith(".state.json"):
                continue
            rec = load_json(f, {})
            if not rec:
                continue
            slug = rec.get("slug") or f.stem
            out.append({**rec, "staged": True, "kind": kind,
                        "state": load_json(sub / f"{slug}.state.json", {})})
    # flat layout fallback: asset content/staging/<slug>.json
    for f in sorted(d.glob("*.json")):
        if f.name.endswith(".state.json"):
            continue
        rec = load_json(f, {})
        if not rec:
            continue
        slug = rec.get("slug") or f.stem
        out.append({**rec, "staged": True, "kind": rec.get("kind") or "deals",
                    "state": load_json(d / f"{slug}.state.json", {})})
    return out


def provider_mark(e, cls=""):
    if e.get("logo"):
        return (f'<span class="cover-mark"><img src="/assets/icons/{esc(e["logo"])}.svg" '
                f'alt="{esc(e["provider"])}" width="34" height="34"></span>')
    return (f'<span class="cover-mark"><span class="offer-logo">'
            f'{esc((e.get("name") or "?")[:1])}</span></span>')


# ------------------------------------------------------------- fragments ----
def nav_html(content, active):
    out = []
    for item in content["nav"]:
        cls = "active" if item["href"] == active else ""
        if item.get("action"):
            cls = "nav-action" + (" active" if item["href"] == active else "")
        out.append(f'<a class="{cls}" href="{esc(item["href"])}">{esc(item["label"])}</a>')
    return "".join(out)


def card_html(e, path):
    status_icon = "&#10003;" if e["verified"] else "&#9679;"
    status_label = "Verified" if e["verified"] else "Placeholder"
    featured = (f'<span class="featured-chip">{esc(e["category"])}</span>'
                if e["featured"] else "")
    return component("offer-card.html", {
        "slug": esc(e["slug"]), "path": esc(path), "kind": esc(e["kind"]),
        "mark": provider_mark(e), "provider": esc(e["provider"]),
        "featured": featured, "name": esc(e["name"]), "description": esc(e["description"]),
        "value": esc(e["value"]), "valueLabel": esc(e["valueLabel"]),
        "duration": esc(e["duration"]), "category": esc(e["category"]),
        "status_class": "verified" if e["verified"] else "placeholder",
        "status_icon": status_icon, "status_label": status_label,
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


def category_cards_html(deals, offers, numbered=True):
    counts = {}
    for e in deals + offers:
        counts[e["categoryKey"]] = counts.get(e["categoryKey"], 0) + 1

    keys = [k for k in CATEGORIES if k in counts]
    if FEATURED_CATEGORY not in keys:
        keys.sort(key=lambda k: -counts[k])
    feature = FEATURED_CATEGORY if FEATURED_CATEGORY in keys else keys[0]
    support = [k for k in keys if k != feature]

    idx = {k: f"{i + 1:02d}" for i, k in enumerate(keys)}

    def card(key, wide=False, feature_card=False):
        name, blurb = CATEGORIES[key]
        n = counts[key]
        tone = "category-feature" if feature_card else ""
        width = "category-card-wide" if wide else ""
        return component("category-card.html", {
            "key": esc(key), "index": idx[key] if numbered else "",
            "name": esc(name), "blurb": esc(blurb),
            "count": n, "count_label": "deal" if n == 1 else "deals",
            "tone_class": tone, "width_class": width,
        })

    out = [f'<div class="category-layout"><div class="category-feature-wrap">{card(feature, feature_card=True)}</div>'
           f'<div class="category-mini-grid">']
    for i, k in enumerate(support):
        out.append(card(k, wide=(len(support) % 2 == 1 and i == len(support) - 1)))
    out.append("</div></div>")
    return "".join(out), len(keys)


def community_cta_html(content, brand):
    c = content["community_cta"]
    return component("community-cta.html", {
        "label": esc(c["label"]), "title": esc(c["title"]), "copy": esc(c["copy"]),
        "button": esc(c["button"]), "href": esc(c["href"]),
    })


# ---------------------------------------------------------------- pages -----
def build():
    tokens = load_json(DESIGN / "tokens.json")
    brand = load_json(CONTENT / "brand.json")
    content = load_json(CONTENT / "content.json")
    deals = load_entries("deals")
    offers = load_entries("offers")
    playbooks = load_json(ASSETS / "playbooks.json", [])
    staged = load_staged() if STAGING else []

    if OUT.exists():
        shutil.rmtree(OUT, ignore_errors=True)
    (OUT / "assets" / "icons").mkdir(parents=True, exist_ok=True)
    for svg in (CHASSIS / "assets" / "icons").glob("*.svg"):
        shutil.copy2(svg, OUT / "assets" / "icons" / svg.name)
    for f in ("site.css", "app.js"):
        shutil.copy2(CHASSIS / "assets" / f, OUT / "assets" / f)
    (OUT / "assets" / "theme.css").write_text(build_theme(tokens), encoding="utf-8")

    def write(path, html_text):
        p = OUT / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(html_text, encoding="utf-8")

    def slots(active):
        return {
            "fontImport": tokens["fontImport"],
            "logo_top": esc(brand["logo_top"]), "logo_bottom": esc(brand["logo_bottom"]),
            "nav": nav_html(content, active),
            "description": esc(content["footer"]["description"]),
            "browse_title": esc(content["footer"]["browse_title"]),
            "browse": "".join(f'<a href="{esc(i["href"])}">{esc(i["label"])}</a>'
                              for i in content["footer"]["browse"]),
            "about_title": esc(content["footer"]["about_title"]),
            "about": "".join(f'<a href="{esc(i["href"])}">{esc(i["label"])}</a>'
                             for i in content["footer"]["about"]),
            "copyright": fill(content["footer"]["copyright"], {"year": "2026"}),
            "legal": "".join(f'<a href="{esc(i["href"])}">{esc(i["label"])}</a>'
                             for i in content["footer"]["legal"]),
        }

    # ---- home ----
    h = content["hero"]
    top = [d for d in deals[:10]]
    counts = {"deals": str(len(deals)), "offers": str(len(offers)),
              "playbooks": str(len(playbooks)),
              "providers": str(len({d["provider"] for d in deals + offers}))}
    metrics = "".join(
        f'<div class="metric"><strong>{fill(m["value"], counts)}</strong>'
        f'<span>{esc(m["label"])}</span></div>' for m in content["metrics"])
    cta = community_cta_html(content, brand)
    strip = (
        f'<section class="provider-strip"><div class="section-shell provider-inner">'
        f'<p>{esc(content["provider_strip"]["label"])}</p><div class="provider-list">'
        + "".join(f'<img src="/assets/icons/{esc(d["logo"])}.svg" alt="{esc(d["provider"])}" loading="lazy">'
                  for d in {d["provider"]: d for d in deals + offers if d.get("logo")}.values())
        + "</div></div></section>")
    pb = content["playbooks_section"]
    pb_rows = "".join(playbook_row(p) for p in playbooks[:6])
    playbooks_section = (
        f'<section class="playbooks-section section-shell"><div class="section-head">'
        f'<p class="eyebrow"><span class="eyebrow-line"></span> {esc(pb["kicker"])}</p>'
        f'<div class="section-heading-row"><div><h2>{pb["title"]}</h2></div>'
        f'<div class="heading-aside"><p>{esc(pb["lede"])}</p>'
        f'<a class="arrow-link" href="{esc(pb["more_href"])}">'
        f'{esc(pb["more"])} <span>&rarr;</span></a></div></div>'
        f'<div class="catalog-table-wrap"><table class="catalog-table">'
        f'<thead><tr><th>Playbook</th><th>Type</th><th>Tags</th><th>Source</th><th></th></tr></thead>'
        f'<tbody>{pb_rows}</tbody></table></div></section>')

    home_body = container("home.html", {
        "hero_eyebrow": esc(h["eyebrow"]), "hero_title": h["title"],
        "hero_lede": esc(h["lede"]),
        "hero_primary": esc(h["primary"]), "hero_primary_href": esc(h["primary_href"]),
        "hero_secondary": esc(h["secondary"]), "hero_secondary_href": esc(h["secondary_href"]),
        "hero_status": (f"{len(deals)} deals"
                        + (f" &middot; {len(offers)} offers" if offers else "")
                        + " &middot; reviewed against provider pages"),
        "provider_strip": strip,
        "featured_kicker": esc(content["featured"]["kicker"]),
        "featured_title": content["featured"]["title"],
        "featured_lede": esc(content["featured"]["lede"]),
        "featured_more": esc(content["featured"]["more"]),
        "featured_more_href": esc(content["featured"]["more_href"]),
        "featured_cards": "".join(card_html(d, f"/deals/{d['slug']}/") for d in top),
        "playbooks_section": playbooks_section,
        "metrics": metrics,
        "faq_kicker": esc(content["faq"]["kicker"]),
        "faq_title": content["faq"]["title"], "faq_lede": esc(content["faq"]["lede"]),
        "faq_items": faq_html(content["faq"]["items"]),
        "community_cta": cta,
    })
    write("index.html", page(f"{brand['name']} — {brand['tagline']}", brand["tagline"],
                             home_body, slots("/")))

    # ---- catalog ----
    for kind, entries in (("deals", deals), ("offers", offers)):
        label = "Deals" if kind == "deals" else "Offers"
        cat = content["catalog"]
        filters = (f'<button class="selected" data-cat="all">All {label.lower()}</button>'
                   + "".join(f'<button data-cat="{esc(k)}">{esc(v[0])}</button>'
                             for k, v in CATEGORIES.items()
                             if any(e["categoryKey"] == k for e in entries)))
        body = container("catalog.html", {
            "hero_eyebrow": fill(cat["hero_eyebrow"], {"kind": label.lower()}),
            "hero_title": fill(cat["hero_title"], {"label": label}),
            "hero_lede": esc(fill(cat["hero_lede_deals" if kind == "deals" else "hero_lede_offers"],
                                  {"label": label})),
            "search_placeholder": fill(cat["search_placeholder"], {"kind": label.lower()}),
            "filters": filters,
            "count": len(entries),
            "results_label": fill(cat["results_label"], {"kind": "deal" if kind == "deals" else "offer"}),
            "normalized_label": esc(cat["normalized_label"]),
            "empty_title": esc(cat["empty_title"]), "empty_body": esc(cat["empty_body"]),
            "kind_label": label,
            "community_cta": cta,
        })
        body += (f'<script>window.DIRECTORY_KIND={json.dumps("deal" if kind == "deals" else "offer")};'
                 f'window.DIRECTORY_DATA={json.dumps(entries, ensure_ascii=False)};</script>')
        active = "/deals/" if kind == "deals" else "/offers/"
        write(f"{kind}/index.html", page(f"{label} — {brand['name']}",
                                         f"Browse {label.lower()} in the {brand['name']} directory.",
                                         body, slots(active)))

    # ---- playbooks ----
    pp = content["playbooks_page"]
    types = sorted({p["type"] for p in playbooks})
    pb_filters = ('<button class="selected" data-cat="all">All playbooks</button>'
                  + "".join(f'<button data-cat="{esc(t)}">{esc(t)}</button>' for t in types))
    pb_body = container("playbooks.html", {
        "hero_eyebrow": esc(pp["hero_eyebrow"]), "hero_title": pp["hero_title"],
        "hero_lede": esc(pp["hero_lede"]),
        "search_placeholder": esc(pp["search_placeholder"]),
        "filters": pb_filters, "count": len(playbooks),
        "results_label": esc(pp["results_label"]),
        "empty_title": esc(pp["empty_title"]), "empty_body": esc(pp["empty_body"]),
        "rows": "".join(playbook_row(p) for p in playbooks),
        "community_cta": cta,
    })
    write("playbooks/index.html", page(f"Playbooks — {brand['name']}",
                                       "Open-source GTM playbooks, skill packs and workflows.",
                                       pb_body, slots("/playbooks/")))

    for p in playbooks:
        write(f"playbooks/{p['slug']}/index.html",
              page(f"{p['name']} — {brand['name']}", p["description"],
                   playbook_detail_html(content, brand, p), slots("/playbooks/")))

    # ---- about / community ----
    about_body = container("page.html", {
        "eyebrow": "About the directory", "title": "A neutral index of<br><em>useful value.</em>",
        "body": about_body_html(), "community_cta": cta,
    })
    write("about/index.html", page(f"About — {brand['name']}", "How the directory works.",
                                   about_body, slots("/about/")))

    community_body = container("page.html", {
        "eyebrow": "Community", "title": "Deals in the site.<br><em>Updates in WhatsApp.</em>",
        "body": community_body_html(content), "community_cta": cta,
    })
    write("community/index.html", page(f"Community — {brand['name']}",
                                      "Join the community for current deal details.",
                                      community_body, slots("/community/")))

    # ---- detail ----
    for kind, entries in (("deals", deals), ("offers", offers)):
        for e in entries:
            write(f"{kind}/{e['slug']}/index.html",
                  page(f"{e.get('name','')} — {brand['name']}", e.get("headline") or "",
                       detail_html(content, brand, e, kind), slots("")))

    # ---- staged blocks (approval view) ----
    flag_index = load_flags()
    for e in staged:
        kind = e["kind"]
        if kind == "playbooks":
            write(f"{kind}/{e['slug']}/index.html",
                  page(f"[staged] {e.get('name','')} — {brand['name']}", e.get("description") or "",
                       playbook_detail_html(content, brand, e, review=e.get("state") or {}, flags=flag_index), slots("")))
            continue
        write(f"{kind}/{e['slug']}/index.html",
              page(f"[staged] {e.get('name','')} — {brand['name']}", e.get("headline") or "",
                   detail_html(content, brand, e, kind, review=e.get("state") or {}, flags=flag_index),
                   slots("")))

    # ---- aliases ----
    for src, dst in (("credits", "deals"), ("products", "offers"), ("contact", "community")):
        write(f"{src}/index.html",
              f'<!doctype html><html><head><meta charset="utf-8">'
              f'<meta http-equiv="refresh" content="0; url=/{dst}/">'
              f'<link rel="canonical" href="/{dst}/"></head>'
              f'<body><p>Redirecting to <a href="/{dst}/">/{dst}/</a>&hellip;</p></body></html>')

    print(f"dist ready: deals={len(deals)} offers={len(offers)} staged={len(staged)} -> {OUT}")


def about_body_html():
    return (
        '<p>Every entry in this directory is a normalized record. The same record renders '
        'as a homepage card, a catalog row, or a full landing page — so the structure never '
        'changes when the content does.</p>'
        '<div class="simple-grid">'
        '<div class="principles"><span>01</span><b>Neutral by default</b>'
        '<p>Deals and offers are described plainly, with no ranking by commission or referral.</p></div>'
        '<div class="principles"><span>02</span><b>Status is explicit</b>'
        '<p>Verified and placeholder entries are marked, and placeholders are never presented as final.</p></div>'
        '<div class="principles"><span>03</span><b>Source stays visible</b>'
        '<p>Every entry links to the provider&rsquo;s own page. No middlemen, no email gates.</p></div>'
        '<div class="principles"><span>04</span><b>Community is per entry</b>'
        '<p>Entry pages open the community for that specific deal, so the details match the page.</p></div>'
        '</div>'
        '<div class="about-band"><span>Data note</span>'
        '<p>Records are imported from public provider pages and marked with their status. '
        'Unconfirmed fields are preserved rather than filled in.</p></div>')


def community_body_html(content):
    return (
        '<p>Entry pages link here for current details, so the conversation matches the deal '
        'or offer you came from. General questions are welcome too.</p>'
        '<div class="about-band"><span>Placeholder</span>'
        f'<p>{esc(content["placeholder"]["community_note"])} '
        f'The live URL is <b>{esc(content["placeholder"]["community_url"])}</b> until the owner supplies one.</p></div>'
        f'<p><a class="button button-primary" href="{esc(content["placeholder"]["community_url"])}" '
        'target="_blank" rel="noopener">Open WhatsApp &#8599;</a></p>')


def playbook_row(p):
    tags = ", ".join(p.get("tags") or [])
    hay = " ".join([p["name"], p["type"], tags, p.get("description") or "", p.get("intro") or ""])
    return (
        f'<tr data-type="{esc(p["type"])}" data-search="{esc(hay).lower()}" '
        f'onclick="location.href=\'/playbooks/{esc(p["slug"])}/\'">'
        f'<td><div class="catalog-cell-name"><span class="catalog-logo-mono">{esc(p["name"][:1])}</span>'
        f'<span class="catalog-name"><b>{esc(p["name"])}</b>'
        f'<span class="catalog-provider">{esc(p["description"][:90])}{"…" if len(p["description"]) > 90 else ""}</span>'
        f'</span></div></td>'
        f'<td>{esc(p["type"])}</td>'
        f'<td>{esc(tags)}</td>'
        f'<td><a class="source-link" href="{esc(p["sourceUrl"])}" target="_blank" rel="noopener" '
        f'onclick="event.stopPropagation()">Source &#8599;</a></td>'
        f'<td><a class="view-label" href="/playbooks/{esc(p["slug"])}/" '
        f'onclick="event.stopPropagation()">View &#8599;</a></td></tr>')


def render_blocks(blocks):
    out = []
    for b in blocks:
        if b["t"] == "p":
            out.append(f"<p>{b['x']}</p>")
        elif b["t"] in ("ul", "ol"):
            tag = b["t"]
            out.append(f"<{tag}>" + "".join(f"<li>{i}</li>" for i in b["items"]) + f"</{tag}>")
        elif b["t"] == "code":
            out.append(f'<pre class="code-block"><code>{b["x"]}</code></pre>')
        elif b["t"] == "table":
            rows = b["rows"]
            if not rows:
                continue
            head = "".join(f"<th>{c}</th>" for c in rows[0])
            body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows[1:])
            out.append(f'<div class="table-wrap"><table><thead><tr>{head}</tr></thead>'
                       f"<tbody>{body}</tbody></table></div>")
    return "".join(out)


def playbook_detail_html(content, brand, p, review=None, flags=None):
    d = content["playbook_detail"]
    review_bar = review_bar_html(review) if review else ""
    flags_bar = flags_html(p.get("slug") or "", flags or "")
    sections = "".join(
        f'<section class="detail-section"><p class="detail-section-label">{esc(s["title"])}</p>'
        f'{render_blocks([{"t": "p", "x": s.get("body", "")}])}</section>'
        for s in (p.get("sections") or []))
    tags = "".join(f'<span class="tag">{esc(t)}</span>' for t in (p.get("tags") or [])[:6])
    return container("playbook-detail.html", {
        "back": esc(d["back"]), "type": esc(p.get("type") or ""),
        "initial": esc((p.get("name") or "P")[:1]),
        "name": esc(p.get("name") or ""), "description": esc(p.get("description") or ""),
        "tags": tags, "review_bar": review_bar, "flags": flags_bar,
        "intro_label": "Overview", "intro": esc(p.get("intro") or p.get("description") or ""),
        "install_label": esc(d["install_label"]), "command": esc(p.get("command") or ""),
        "source_label": esc(d["source_label"]), "repo": esc(p.get("repoUrl") or ""),
        "page_label": esc(d["page_label"]), "page": esc(p.get("sourceUrl") or ""),
        "repo_url": esc(p.get("repoUrl") or p.get("sourceUrl") or "#"),
        "imported_note": esc(d["imported_note"]), "sections": sections,
    })


def load_flags():
    """Advisory flags from pipeline/anomalies.mjs, keyed by slug."""
    p = ROOT / "state" / "anomalies.json"
    if not p.exists():
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}
    out = {}
    for f in data.get("flags", []):
        for slug in f.get("slugs", []):
            out.setdefault(slug, []).append(f)
    return out


def flags_html(slug, flags=None):
    rows = (flags or {}).get(slug) or []
    if not rows:
        return ""
    items = "".join(
        f'<li><span class="flag flag-{esc(f["severity"])}">{esc(f["severity"])}</span>{md(f["detail"])}</li>'
        for f in rows)
    return f'<section class="review-flags"><h3>Review notes</h3><ul>{items}</ul></section>'


def review_bar_html(state):
    """Approval bar for a staged block. Decision links come from the state file."""
    slug = state.get("slug") or ""
    st = state.get("state") or "pending"
    labels = {"pending": "Awaiting review", "approved": "Accepted", "rejected": "Rejected",
              "rewrite": "Rewrite requested", "stale": "Stale — re-review needed"}
    pr = state.get("pr") or ""
    base = pr or "#"
    meta = []
    if state.get("batch"):
        meta.append(esc(str(state["batch"])))
    if state.get("iteration") and int(state["iteration"]) > 1:
        meta.append(f"iteration {state['iteration']}")
    note = state.get("note") or ""
    note_block = (f'<p class="review-note"><b>Rewrite request:</b> {esc(note)}</p>'
                  if note else "")
    hint = ("This is a staged block. It is not on the production site."
            + (f' Decision record: <a href="{esc(base)}" target="_blank" rel="noopener">{esc(base)}</a>'
               if pr else " Decision link not set yet."))
    return component("review-bar.html", {
        "state": esc(st), "state_label": esc(labels.get(st, st)),
        "meta": " · ".join(meta), "note_block": note_block,
        "accept_href": esc(base), "reject_href": esc(base), "rewrite_href": esc(base),
        "accept_label": "Accept", "reject_label": "Reject", "rewrite_label": "Rewrite",
        "hint": hint,
    })


def detail_html(content, brand, e, kind, review=None, flags=None):
    d = content["detail"]
    path = f"/{kind}/{e['slug']}/"
    back_href = "/deals/" if kind == "deals" else "/offers/"
    back_label = d["back_deals"] if kind == "deals" else d["back_offers"]
    review_bar = review_bar_html(review) if review else ""
    flags_bar = flags_html(e["slug"], flags or {})

    raw_sections = e.get("sections") or []
    sections = {s.get("title", "").lower(): s for s in raw_sections}
    overview = sections.get("overview", {})
    included = sections.get("what's included", {})
    fallback_body = e.get("overview") or e.get("description") or ""
    about_text = (overview.get("body") or fallback_body or "").split("\n\n")[0]
    details_text = overview.get("body") or e.get("details") or fallback_body or ""

    specs = [
        ("Value", f'{e.get("value", "")} {e.get("valueLabel", "")}'.strip()),
        ("Duration", e.get("duration") or "Not specified"),
        ("Stage", e.get("stage") or d["not_specified"]),
        ("Region", e.get("region") or d["not_specified"]),
        ("Category", e.get("category") or "Not specified"),
    ]
    specs_html = "".join(
        f'<div class="spec-cell"><span>{esc(k)}</span><b>{esc(v)}</b></div>' for k, v in specs)

    _PLACEHOLDER = re.compile(r"^(not specified|n/?a|none|unknown|no restrictions recorded)\.?$", re.I)
    rules = [ln.strip("- ").strip() for ln in (e.get("eligibility") or "").splitlines()
             if ln.strip() and not _PLACEHOLDER.match(ln.strip("- ").strip())]
    rules_html = "".join(f"<li>{md(r)}</li>" for r in rules) or f"<li>{esc('No restrictions recorded.')}</li>"

    benefits = [str(b).strip() for b in (e.get("benefits") or []) if str(b).strip()]
    for ln in (included.get("body") or "").splitlines():
        ln = ln.strip()
        if ln.startswith("- "):
            benefits.append(ln[2:].strip())
    benefits_html = ""
    if benefits:
        benefits_html = (f'<div class="benefits"><h3>{esc(d["benefits_title"])}</h3><ul>'
                         + "".join(f"<li>{md(b)}</li>" for b in benefits) + "</ul></div>")

    tags_html = "".join(f'<span class="tag">{esc(t)}</span>' for t in (e.get("tags") or [])[:4])

    detail_faq = ""
    if e.get("faq"):
        items = "".join(
            f'<details><summary>{esc(q["q"])}</summary><p>{md(q["a"])}</p></details>'
            for q in (e.get("faq") or []))
        detail_faq = f'<section class="detail-section detail-faq">{items}</section>'

    mark = (f'<img src="/assets/icons/{esc(e["logo"])}.svg" alt="">'
            if e.get("logo") else f'<span class="offer-logo">{esc(e["name"][:1])}</span>')

    return container("detail.html", {
        "back_href": esc(back_href), "back_label": esc(back_label),
        "review_bar": review_bar, "flags": flags_bar,
        "kicker": esc(e.get("category") or ""), "mark": mark, "name": esc(e.get("name") or ""),
        "headline": esc(e.get("headline") or ""), "tags": tags_html,
        "about": md(about_text), "specs_title": esc(d["specs_title"]),
        "specs": specs_html, "rules_title": esc(d["rules_title"]), "rules": rules_html,
        "details_title": esc(d["details_title"]), "details": md(details_text),
        "benefits": benefits_html,
        "source_label": esc(e.get("provider") or ""), "source_url": esc(e.get("sourceUrl") or ""),
        "redeem_label": esc(d["redeem_label"]),
        "next_title": esc(d["next_title"]), "next_copy": esc(d["next_copy"]),
        "next_button": esc(d["next_button"]), "community_href": "/community/",
        "detail_faq": detail_faq,
    })


if __name__ == "__main__":
    build()
