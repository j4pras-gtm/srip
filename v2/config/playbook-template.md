# Playbook copy template

Fluid by design — the shape stays, the length follows the material. One playbook =
one block. **No emoji.** Sources are debranded in the prose; provenance is kept
separately so nothing is hidden.

---

## 1. Title

What the playbook achieves, not who wrote it. Plain noun phrase.

- Good: `Identify anonymous website visitors and reach them with AI`
- Avoid: `How ColdIQ Built a $4M/Year Agency`

## 2. Meta line

Format and effort, only what is true: `7 steps · ~9 min read` ·
`Skill pack · 3 commands` · `Workflow · ~30 min setup`

## 3. Summary — around 30 words

What the reader ends up able to do. Outcome, not hype.

## 4. Details — fluid

Whatever the playbook actually needs, in whatever order reads best:

- **Prerequisites** — accounts, keys, installs
- **Steps** — numbered, one action each
- **Tools** — named with purpose ("Clay for enrichment"), linked
- **Prompts / code** — in fenced blocks, verbatim
- **Caveats** — cost, limits, what breaks

Drop any section the playbook does not need. Long builds can run long.

## 5. Source

One line, always last:

```
Source: <original url>   (retrieved <date>)
```

Functional references stay in the prose (tool names, commands, links). Branding
does not — it moves here.

---

## Debranding rules

Do:
- Keep tool, product, model and command names — they are functional, and changing
  them breaks the instructions.
- Keep numbers that describe the method (`7 steps`, `$2 per listing`).
- Write the prose so it works for any reader.

Do not:
- Name the source company, agency or author in the prose.
- Carry first-person company claims (`we booked 62 meetings`) into the copy.
  Restate as method, or drop it if it cannot be supported.
- Carry revenue, follower or award boasts unless the playbook is specifically
  about that result.
- Invent metrics that the source did not state.

Before → after:

```
Before  The exact playbook Michel Lieben would run if he had to restart
        ColdIQ today: pick a wedge you can dominate, build trust in public,
        and do one revenue-generating activity every single day.

After   Pick a wedge you can dominate, build trust in public, and do one
        revenue-generating activity every day.

        Source: https://coldiq.com/guides/million-dollar-cold-email-agency-2026
```

---

## Worked example

**Identify anonymous website visitors and reach them with AI**

7 steps · ~9 min read

Turn anonymous traffic into named prospects: identify visitors, filter for the
people who matter, and send outreach tied to the page they actually read.

- Install a person-level identification pixel on the site
- Pipe identified visitors into an enrichment table
- Filter to decision makers by role, firm size and fit
- Generate personalised copy from the specific page each person visited
- Send through your outbound tool; keep sending under its rate limits
- Watch cost per identified visitor — enrichment is the expensive step
- Suppress existing customers and closed opportunities before sending

Tools: identification pixel · Clay · Smartlead

Source: https://coldiq.com/guides/identify-anonymous-website-visitors
