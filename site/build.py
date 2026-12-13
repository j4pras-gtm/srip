#!/usr/bin/env python3
"""
build.py — generate the local Siterip credits site.

Reads:  data/imported/credit-cards.json  (card-level fields)
        data/programs/*.json             (long-form page content)
Writes: site/index.html, site/credits/index.html, site/credits/<slug>.html,
        site/assets/data/credits.js, site/assets/img/logo.svg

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

# Source-data link corrections. The imported reference data pointed OpenAI at
# https://openai.com/forum/ which returns 404; the official program page is
# https://openai.com/startups/ (verified 200). Recorded here, not silently
# rewritten in the imported dataset — see site/README.md.
LINK_FIXES = {
    "openai": "https://openai.com/startups/",
}

def esc(s):
    return html.escape(str(s or ""), quote=True)

def load_json(p):
    with open(os.path.join(ROOT, p), encoding="utf-8") as f:
        return json.load(f)

def load_programs():
    d = {}
    pdir = os.path.join(ROOT, "data", "programs")
    for fn in sorted(os.listdir(pdir)):
        if fn.endswith(".json"):
            r = load_json(os.path.join("data", "programs", fn))
            d[r["slug"]] = r
    return d

# ------------------------------------------------------------------ assets --

LOGO = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" role="img" aria-label="Siterip">
  <rect width="64" height="64" rx="16" fill="#ff5722"/>
  <path d="M42 22c-2.6-2.6-6.6-4-10.6-4-5.6 0-9.4 2.8-9.4 7 0 4.6 4 6.4 9.2 7.6l2.4.5c3.2.7 4.6 1.7 4.6 3.6 0 2.2-2.2 3.7-5.6 3.7-3.2 0-6.1-1.3-8-3.4"
        fill="none" stroke="#fff" stroke-width="4.4" stroke-linecap="round"/>
</svg>
"""

def write(path, content):
    full = os.path.join(SITE, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8") as f:
        f.write(content)
    print("wrote", path, len(content))

# ------------------------------------------------------------------ shells --

HEAD_TOP = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<meta name="description" content="{desc}">
<link rel="canonical" href="https://{domain}{canonical}">
<link rel="icon" type="image/svg+xml" href="/assets/img/logo.svg">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:ital,wght@0,400;0,500;0,600;0,700;0,800;1,500&family=Inter:wght@400;500;600;700&display=swap">
<link rel="stylesheet" href="/assets/css/styles.css">
</head>
<body>
<header class="site-header">
  <div class="container nav">
    <a href="/credits/" class="nav__logo">Site<span>rip</span></a>
    <button class="nav__toggle" aria-label="Toggle menu" aria-expanded="false">&#8801;</button>
    <ul class="nav__links">
      <li><a href="/credits/">Credits</a></li>
      <li><a href="/credits/#methodology">Methodology</a></li>
      <li><a href="/credits/#faq">FAQ</a></li>
      <li><a class="nav__cta" href="/credits/">Browse credits</a></li>
    </ul>
  </div>
</header>
<main>
"""

FOOTER = """
</main>
<footer class="site-footer">
  <div class="container">
    <div class="footer-brand">
      <div class="footer-brand__lead">
        <a href="/credits/" class="nav__logo">Site<span>rip</span></a>
        <p>A curated, founder-first directory of $485k+ in credits and perks for early-stage
        startups. We track {n} verified programs across cloud, AI, and developer tools &mdash;
        so you can extend runway and ship faster.</p>
      </div>
      <div class="footer-brand__stats" aria-label="Site stats">
        <div><strong>{n}</strong><span>Programs</span></div>
        <div><strong>$485k+</strong><span>In credits</span></div>
        <div><strong>3</strong><span>Categories</span></div>
      </div>
    </div>
    <div class="footer-grid">
      <div>
        <h5>Top credits</h5>
        <ul>{top} </ul>
      </div>
      <div>
        <h5>Categories</h5>
        <ul>
          <li><a href="/credits/?category=cloud">Cloud &amp; Infra</a></li>
          <li><a href="/credits/?category=ai">AI &amp; Dev Intelligence</a></li>
          <li><a href="/credits/?category=devtools">Developer Tools</a></li>
        </ul>
      </div>
      <div>
        <h5>Directory</h5>
        <ul>
          <li><a href="/credits/">All credits</a></li>
          <li><a href="/credits/#methodology">How we verify</a></li>
          <li><a href="/credits/#faq">Common questions</a></li>
        </ul>
      </div>
    </div>
    <div class="footer-bottom">
      <span>&copy; <span data-year>2026</span> {brand} &middot; {domain}</span>
      <span>Independent local recreation. Not affiliated with any provider.</span>
    </div>
  </div>
</footer>
<script src="/assets/data/credits.js"></script>
<script src="/assets/js/app.js"></script>
</body>
</html>
"""

def footer(cards):
    top = "".join(
        f'\n            <li><a href="/credits/{esc(c["slug"])}.html">{esc(c["name"])}'
        f'<span class="footer-amount">{esc(c["amount"])}</span></a></li>'
        for c in sorted(cards, key=lambda x: float(re.sub(r"[^\d.]", "", x["amount"].split("+")[0]) or 0), reverse=True))
    return FOOTER.format(n=len(cards), top=top, brand=BRAND, domain=DOMAIN)

# ----------------------------------------------------------------- listing --

def listing_page(cards):
    body = """
    <section class="home-section home-hero">
      <div class="container">
        <div class="home-hero__grid">
          <p class="home-hero__eyebrow">Directory &middot; {n} verified programs</p>
          <h1>Every startup credit, in <em>one</em> place.</h1>
          <p class="home-hero__lede">
            A curated directory of $485,000+ in verified credits and perks for early-stage founders &mdash;
            cloud, AI, and developer tools. Apply directly on the official program page.
            No fees, no referrals, no email gates.
          </p>
          <div class="home-hero__actions">
            <a href="#credits-grid" class="btn btn--accent">Browse all credits</a>
            <a href="#methodology" class="btn btn--secondary">How we verify</a>
          </div>
          <div class="home-hero__meta">
            <span class="dot" aria-hidden="true"></span>
            <span>{n} active programs &middot; $485k+ total &middot; last reviewed this week</span>
          </div>
        </div>
      </div>
    </section>

    <section class="section">
      <div class="container">
        <header class="section-head">
          <p class="section-eyebrow">All programs</p>
          <h2>Every verified startup credit, ranked by face value</h2>
          <p class="section-lede">
            We track {n} active credit programs from the largest cloud, AI, and developer-tool providers.
            Every program below is currently accepting applications, verified by our team within the last 7 days,
            and links directly to the official application page &mdash; no middlemen, no email gates.
          </p>
        </header>
        <div id="listing-active" class="listing-active" hidden></div>
        <p id="listing-meta" class="section-eyebrow"></p>
        <div class="listing-grid" id="credits-grid"></div>
      </div>
    </section>

    <section class="section" id="methodology">
      <div class="container">
        <header class="section-head">
          <p class="section-eyebrow">Methodology</p>
          <h2>How we verify every startup credit program</h2>
        </header>
        <div class="how-we-verify">
          <article class="how-step">
            <p class="how-step__num">01</p>
            <h3>Direct provider sources</h3>
            <p>Every credit value, eligibility rule, and validity period is read directly from the provider's official application page or partner portal &mdash; never from third-party blogs.</p>
          </article>
          <article class="how-step">
            <p class="how-step__num">02</p>
            <h3>Weekly re-checks</h3>
            <p>We re-validate every active link, credit amount, and eligibility list weekly. Programs that pause or change tier sizes are updated within 7 days.</p>
          </article>
          <article class="how-step">
            <p class="how-step__num">03</p>
            <h3>Founder-tested</h3>
            <p>Where possible we cross-check approval notes from real founders we've worked with, so the "ease of approval" signal on each card reflects real-world experience.</p>
          </article>
          <article class="how-step">
            <p class="how-step__num">04</p>
            <h3>No referral kickbacks</h3>
            <p>We don't take referral cuts on any free credit program. Rankings are based purely on dollar value, validity period, and approval rate &mdash; never on commercial relationships.</p>
          </article>
        </div>
      </div>
    </section>

    <section class="section" id="faq">
      <div class="container">
        <header class="section-head">
          <p class="section-eyebrow">Frequently asked</p>
          <h2>Common questions about startup credits</h2>
        </header>
        <div class="post-faq">
          <details class="faq-item" open>
            <summary><h3>What are startup credits?</h3></summary>
            <p>Startup credits are free service vouchers given by cloud, AI, and developer-tool providers to early-stage companies. They typically range from $1,000 to $200,000 in face value, are valid for 1&ndash;2 years, and cover services like AWS EC2, Google Cloud Run, OpenAI API calls, GitHub Enterprise seats, and more.</p>
          </details>
          <details class="faq-item">
            <summary><h3>Are these credits really free?</h3></summary>
            <p>Yes &mdash; every program in this directory is 100% free for eligible startups. There are no application fees, no email gates on our side, and no kickbacks taken from providers. You apply directly on the provider's official page.</p>
          </details>
          <details class="faq-item">
            <summary><h3>Can I stack multiple credit programs?</h3></summary>
            <p>Yes. Most credits are independent of each other &mdash; for example, you can hold AWS Activate, Google for Startups Cloud, GitHub Copilot, and OpenAI credits simultaneously. Sequencing guidance lives in our stacking overview.</p>
          </details>
          <details class="faq-item">
            <summary><h3>What's the typical eligibility?</h3></summary>
            <p>Most programs require: a registered legal entity, less than $5M raised (or pre-seed/seed stage), founded within the last 5&ndash;10 years, and a working product or website. AWS Activate Founders has the loosest requirements; Google for Startups AI-First has the strictest.</p>
          </details>
          <details class="faq-item">
            <summary><h3>How long does approval take?</h3></summary>
            <p>Self-served programs (AWS Activate Founders, Vultr) approve within 24&ndash;72 hours. Reviewed programs (Google for Startups, GitHub for Startups) take 1&ndash;4 weeks. We list typical timelines on each program's detail page.</p>
          </details>
          <details class="faq-item">
            <summary><h3>What if I'm not approved?</h3></summary>
            <p>If you're declined, the most common reasons are: missing legal entity, no working product/website, or already over the funding cap. You can usually re-apply 90 days later after addressing the issue. Try a smaller-tier program first to build a track record.</p>
          </details>
        </div>
      </div>
    </section>
""".format(n=len(cards))
    return (HEAD_TOP.format(title=f"{BRAND} — Every startup credit, in one place",
                            desc=f"{len(cards)} verified startup credit programs, ranked by face value. Free to apply, no fees, no email gates.",
                            domain=DOMAIN, canonical="/credits/")
            + body + footer(cards))

# ----------------------------------------------------------------- detail ---

SECTION_IDS = ["overview", "whats-included", "eligibility", "how-to-apply", "tips", "faq"]

def detail_page(card, prog, cards):
    slug = card["slug"]
    brand = esc(card["brand"])
    related = [c for c in cards if c["category"] == card["category"] and c["slug"] != slug][:3]
    rel_html = "".join(
        f'<a class="related-card" href="/credits/{esc(c["slug"])}.html">'
        f'<h3>{esc(c["name"])}</h3><p>{esc(c["amount"])} &middot; {esc(c["expires"])}</p></a>'
        for c in related)

    blocks = []
    toc = []
    for n, s in enumerate(prog["sections"]):
        sid = SECTION_IDS[n] if n < len(SECTION_IDS) else f"section-{n+1}"
        title = esc(s["heading"] or s["title"])
        toc.append(f'<li><a href="#{sid}"><span>{esc(s["num"])}</span>{esc(s["title"])}</a></li>')
        if s["title"].strip().lower() == "faq":
            inner = '<div class="detail-faq">' + "".join(
                f'<details class="faq-item"{(" open" if i == 0 else "")}>'
                f'<summary>{esc(q["q"])}</summary><p>{esc(q["a"])}</p></details>'
                for i, q in enumerate(prog["faq"])) + "</div>"
        else:
            cls = " detail-section--checks" if n == 1 else ""
            inner = md_block(s["body"])
        blocks.append(
            f'<section id="{sid}" class="detail-section{cls}">\n'
            f'  <span class="detail-section__eyebrow">{esc(s["num"])} — {esc(s["title"])}</span>\n'
            f'  <h2 class="detail-section__title">{title}</h2>\n'
            f'  {inner}\n'
            f'</section>')
    sections = "\n\n          ".join(blocks)
    toc_html = "\n".join(toc)
    cat = esc(card["category"].capitalize())
    tags = "".join(f'<span class="tag">{esc(t)}</span>' for t in card.get("tags", []))

    body = f"""
    <div class="detail-page__banner" style="--dc:{brand}"></div>
    <section class="detail-page__hero">
      <div class="container">
        <nav class="breadcrumb" aria-label="Breadcrumb">
          <a href="/credits/">Home</a> <span>/</span>
          <a href="/credits/">Credits</a> <span>/</span>
          <a href="/credits/?category={esc(card["category"])}">{cat}</a> <span>/</span>
          <span>{esc(card["name"])}</span>
        </nav>
        <div class="detail-page__lockup">
          <div class="detail-page__logo" style="--dc:{brand}">
            <img src="/assets/icons/{esc(card["logo"])}.svg" alt="" width="44" height="44">
          </div>
          <div></div>
          <div class="detail-page__amount">
            <span class="detail-page__amount-num">{esc(card["amount"])}</span>
            <span class="detail-page__amount-lbl">In credits</span>
          </div>
        </div>
        <div class="detail-page__title-row">
          <p class="detail-page__provider">{esc(card["provider"])}</p>
          <h1 class="detail-page__title">{esc(card["name"])}</h1>
          <p class="detail-page__summary">{esc(prog["description"])}</p>
          <div class="detail-page__tags">{tags}</div>
          <div class="detail-page__cta">
            <a class="btn btn--accent" href="{esc(card["link"])}" target="_blank" rel="noopener">Apply on {esc(card["provider"])} &rarr;</a>
            <a class="btn btn--secondary" href="/credits/">All credits</a>
          </div>
        </div>
      </div>
    </section>

    <section class="detail-facts">
      <div class="container">
        <ul class="detail-facts__list">
          <li><span class="detail-facts__lbl">Amount</span><span class="detail-facts__val">{esc(card["amount"])}</span></li>
          <li><span class="detail-facts__lbl">Validity</span><span class="detail-facts__val">{esc(prog["validity"])}</span></li>
          <li><span class="detail-facts__lbl">Stage</span><span class="detail-facts__val">{esc(prog["stage"])}</span></li>
          <li><span class="detail-facts__lbl">Region</span><span class="detail-facts__val">{esc(prog["region"])}</span></li>
          <li><span class="detail-facts__lbl">Category</span><span class="detail-facts__val">{cat}</span></li>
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
              <div class="detail-apply__logo">
                <img src="/assets/icons/{esc(card["logo"])}.svg" alt="" width="22" height="22">
              </div>
              <div>
                <p class="detail-apply__provider">{esc(card["provider"])}</p>
                <p class="detail-apply__amount">{esc(card["amount"])}</p>
              </div>
            </div>
            <a class="btn btn--accent detail-apply__btn" href="{esc(card["link"])}" target="_blank" rel="noopener">Apply on {esc(card["provider"])}</a>
            <a class="btn btn--secondary detail-apply__btn" href="{esc(card["link"])}" target="_blank" rel="noopener">Visit official page</a>
            <p class="detail-apply__note">Apply directly. No fees, no referrals.</p>
          </div>
          <nav class="detail-toc" aria-label="On this page">
            <p class="detail-toc__title">On this page</p>
            <ul>
              {toc_html}
            </ul>
          </nav>
        </aside>
      </div>

      <div class="detail-cta">
        <div>
          <p class="detail-cta__title">Ready to apply for {esc(card["name"])}?</p>
          <p class="detail-cta__copy">{esc(prog.get("readyToApply", ""))}</p>
        </div>
        <a class="btn btn--accent" href="{esc(card["link"])}" target="_blank" rel="noopener">Apply on {esc(card["provider"])} &rarr;</a>
      </div>

      <section class="detail-related">
        <div class="section-head">
          <div>
            <h2>Related credits</h2>
            <p class="section-lede">More offers in {esc(card["category"])}.</p>
          </div>
          <a href="/credits/?category={esc(card["category"])}">See all in {esc(card["category"])} &rarr;</a>
        </div>
        <div class="related-grid">{rel_html}</div>
      </section>
    </div>
"""
    return (HEAD_TOP.format(title=f"{card['name']} — {BRAND}",
                            desc=card["summary"],
                            domain=DOMAIN, canonical=f"/credits/{slug}.html")
            + body + footer(cards))

def md_inline(s):
    s = esc(s)
    s = re.sub(r'\[([^\]]+)\]\(([^)]+)\)', r'<a href="\2">\1</a>', s)
    s = re.sub(r'\*\*([^*]+)\*\*', r'<strong>\1</strong>', s)
    s = re.sub(r'(?<![\w*])\*([^*\n]+)\*(?![\w*])', r'<em>\1</em>', s)
    return s

def md_block(text):
    """Section bodies are markdown-ish: paragraphs, bulleted/numbered lists,
    **bold**, *italic*, [links](url)."""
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
            flush_para(); flush_lists()
    flush_para(); flush_lists()
    return "\n".join(out)

# ------------------------------------------------------------------- main ---

def main():
    cards = load_json(os.path.join("data", "imported", "credit-cards.json"))
    for c in cards:
        c["slug"] = c["page"].split("/")[-1]
        c["link"] = LINK_FIXES.get(c["slug"], c["link"])
    progs = load_programs()

    cards.sort(key=lambda c: float(re.sub(r"[^\d.]", "", c["amount"].split("+")[0]) or 0), reverse=True)

    write("assets/img/logo.svg", LOGO)
    write("index.html",
          '<!doctype html><html lang="en"><head><meta charset="utf-8">'
          '<meta http-equiv="refresh" content="0; url=/credits/">'
          '<title>Siterip</title></head><body><p>Redirecting to '
          '<a href="/credits/">siterip.dev/credits</a></p></body></html>')
    write("credits/index.html", listing_page(cards))

    js = "window.CREDITS_DATA = " + json.dumps(
        [{k: c.get(k) for k in ("slug", "name", "provider", "logo", "handle", "brand",
                                "amount", "category", "stage", "region", "tags",
                                "summary", "expires", "link")} for c in cards],
        ensure_ascii=False, indent=2) + ";\n"
    write("assets/data/credits.js", js)

    for c in cards:
        p = progs.get(c["slug"])
        if not p:
            print("MISSING program content for", c["slug"])
            continue
        write(f"credits/{c['slug']}.html", detail_page(c, p, cards))
    print(f"brand={BRAND} domain={DOMAIN} cards={len(cards)}")

if __name__ == "__main__":
    main()
