# Playbook copy template

Fluid inside, fixed outside. One playbook = one record.

## Debranding rules (apply first)

1. **Remove the publisher.** No brand, company or author names in display copy.
   "ColdIQ built..." becomes "This playbook..." or "Build...".
2. **Remove personal identity.** Founder names, headshots, "I built a $4M agency".
3. **Strip results that belong to the author.** Revenue, follower counts, meeting
   numbers, "we booked 62 meetings" — these are claims about their business, not
   instructions for the reader.
4. **Keep anything functional.** Tool names, step counts, prompts, commands,
   thresholds and links stay verbatim — changing them would break the play.
5. **Keep provenance out of the prose.** Source URL and retrieval date live in the
   record, not in the copy.
6. If a sentence cannot survive debranding, cut it rather than rewording it weakly.

## Structure

**1. Title** — what the reader ends up able to do. No author, no brand.
Build a LinkedIn Content Hub with Claude Code

**2. Summary — around 30 words**
What it produces, for whom, in roughly how long.

**3. Body — fluid length, sectioned**
Use whichever sections the playbook actually needs:
- What you need before starting (accounts, access, budget)
- Steps, numbered, one action each
- Pitfalls and checks that stop a silent failure
- Prompts or code, in fenced blocks
Do not pad to a word count. A 5-step play stays 5 steps.

**4. Stack** — tools named factually, with what each one does in this play.

**5. Source** — link + date retrieved. Not part of the reader-facing copy.

## Worked example (debranded from a ColdIQ guide)

**Identify Anonymous Website Visitors and Reach Them**

Turn anonymous traffic into named prospects: identify visitors, filter for the
people worth pursuing, and follow up with message shaped by the page they read.

**What you need**
- A person-level identification pixel on your site
- A data-enrichment workspace
- An outbound sending tool

**Steps**
1. Install the identification pixel and confirm it fires on a test page.
2. Pipe identified visitors into your enrichment workspace.
3. Filter for decision makers using firmographic and intent signals.
4. Build a personalization column from the exact page each person visited.
5. Send through your outbound tool, one sequence per page topic.
6. Check the first ten sends manually before scaling volume.

**Stack** — identification pixel · enrichment workspace · outbound sending tool

## Notes

- Verified on the earlier import: zero publisher-brand mentions in titles,
  descriptions, intros or sections; commands and repository URLs left intact.
- Never soften a working instruction to hide its origin. Debrand the wrapper,
  not the mechanism.
