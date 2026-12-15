/**
 * Note intent — one interpreter for everything a reviewer types.
 *
 * Both the rewrite queue and the third-party source classifier read THIS
 * result, so a comment cannot mean two different things in two places.
 *
 *   interpretNote("mirror the vendor layout")
 *     -> { instruction: "...", thirdParty: null }              // an edit request
 *   interpretNote("this is a third-party aggregator")
 *     -> { instruction: "...", thirdParty: {kind:'third_party', ambiguous:false} }
 *   interpretNote("aggregator listing — also tighten the headline")
 *     -> thirdParty.ambiguous = true                           // needs a human
 */

// An explicit claim about where the content came from.
const SOURCE_CLAIM = new RegExp([
  "\\bthird[\\s_-]?party\\b",
  "\\baggregator\\b",
  "\\bdirectory\\b",
  "\\blisting site\\b",
  "\\bcurated list\\b",
  "\\bdeals? roundup\\b",
  "\\bnot the (official|vendor|provider|publisher)\\b",
  "\\bmirror of the (provider|vendor|official)\\b",
].join("|"), "i");

// Words that mean the note is about how the page reads, not where it came from.
const EDIT_WORDS = new RegExp([
  "layout", "typography", "typeface", "font", "colou?r", "palette", "spacing",
  "hero", "headline", "subhead", "wording", "tone", "image", "imagery",
  "logo", "screenshot", "icon", "section order", "intro paragraph", "cta",
].join("|"), "i");

export function interpretNote(comment) {
  const text = String(comment || "").trim();
  const claims = SOURCE_CLAIM.test(text);
  const edits = EDIT_WORDS.test(text);

  let thirdParty = null;
  if (claims) {
    thirdParty = {
      kind: "third_party",
      ambiguous: edits,
      reason: edits
        ? "the note claims a third-party source AND asks for edits — confirm before recording"
        : "reviewer identified the source as a third-party listing",
    };
  }
  return { instruction: text, thirdParty };
}

/** Back-compat shim: does this note identify a third-party source? */
export function noteSuggestsThirdParty(comment) {
  const { thirdParty } = interpretNote(comment);
  return Boolean(thirdParty && !thirdParty.ambiguous);
}
