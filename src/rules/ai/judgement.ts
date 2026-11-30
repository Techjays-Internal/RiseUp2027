// AI-judged rules. Each has a rubric; the judge (src/judge.ts) evaluates all enabled AI rules for a page
// (or the site) in one model call and returns findings with concrete suggestions.
// To add one: append a defineRule({ kind: "ai", rubric: "..." }) here or in a new file.
import { defineRule } from "../define.ts";

export default [
  defineRule({
    id: "text.grammar", name: "Grammar & spelling", category: "text", scope: "page", kind: "ai", severity: "warning",
    description: "Story text and titles are free of grammar, spelling and punctuation mistakes",
    rubric: "List every grammar, spelling, punctuation or word-choice mistake in the story text and titles. Quote the exact wrong text as `target` and give the corrected text as `suggestion`. Indian and British spellings are fine. Do not flag style choices or deliberate fragments used for rhythm.",
  }),
  defineRule({
    id: "text.voice", name: "Easy yet witty/poetic voice", category: "text", scope: "page", kind: "ai", severity: "warning",
    description: "The text is easy to read yet has a little wit or poetry; not flat, not purple",
    rubric: "Score the story's voice 1-5: 1 = flat/generic or overwritten purple prose, 3 = clear but plain, 5 = easy to read AND has a touch of wit or poetry (a fresh image, a playful turn) without being hard to follow. Fail if score ≤ 2, warn if 3. In `message` give the score as 'voice N/5' and why; in `suggestion` rewrite the weakest sentence in a better voice.",
  }),
  defineRule({
    id: "cliche.semantic", name: "Fresh phrasing (AI)", category: "cliche", scope: "page", kind: "ai", severity: "info",
    description: "No generic, could-be-anyone phrasing that the cliché lexicon misses",
    rubric: "Find sentences that are generic stock phrasing a client has read on a hundred portfolios (even if not a famous cliché): vague praise, empty adjectives, interchangeable claims. Quote each as `target` and give a specific, fresher rewrite as `suggestion` using details from the page. Max 4. Pass if none.",
  }),
  defineRule({
    id: "text.story-shape", name: "Story shape", category: "text", scope: "page", kind: "ai", severity: "info",
    description: "The text covers the brief, the approach and the result",
    rubric: "Does the story say (a) what the brief/occasion was, (b) how it was approached or shot, (c) what came of it? Fail if two are missing, warn if one is missing; name the missing parts in `message`.",
  }),
  defineRule({
    id: "text.title-quality", name: "Evocative titles", category: "media", scope: "page", kind: "ai", severity: "info",
    description: "Photo/video titles add meaning (place, moment, feeling) rather than restating the obvious",
    rubric: "Judge the photo/video titles as a set: do they add meaning (a moment, place, feeling) or just label the obvious ('Bride', 'Shoe 2')? Warn if most are flat; give 2 example rewrites in `suggestion`.",
  }),
  defineRule({
    id: "text.reading-experience", name: "Reading experience", category: "text", scope: "page", kind: "ai", severity: "info",
    description: "Overall reading quality and experience of the page, as a client would feel it (1-5)",
    rubric: "Imagine a potential client reading this page top to bottom. Score the reading experience 1-5 (pacing, clarity, does the text earn its place next to the visuals?). Always report it: severity 'info' with message 'experience N/5: <why>'; use 'warning' if N ≤ 2.",
  }),
  defineRule({
    id: "trust.hero-clarity", name: "5-second clarity", category: "trust", scope: "site", kind: "ai", severity: "warning",
    description: "From the hero, tagline and about text, a visitor can tell in 5 seconds what you do, for whom, and where",
    rubric: "Read only the hero title, hero subtitle, tagline and about text. Can a visitor say within 5 seconds what this creator does, for whom, and where? Warn if any of the three is unclear; suggest a sharper hero line in `suggestion`.",
  }),
  defineRule({
    id: "trust.niche-clarity", name: "Niche clarity", category: "trust", scope: "site", kind: "ai", severity: "info",
    description: "The set of projects makes a clear case for a specialty (or a deliberate range)",
    rubric: "Looking at the list of projects and sections, is there a clear specialty or a deliberate range? Or does it read as scattered? Warn if scattered and suggest how to group or lead with a specialty.",
  }),
  defineRule({
    id: "structure.page-order", name: "Strongest work first", category: "structure", scope: "site", kind: "ai", severity: "info",
    description: "Navigation order and pinned projects put the strongest, most recent work first",
    rubric: "Given the ordered list of pages (with pinned flags, counts and dates), are the strongest and most recent projects first? If not, propose a better top-3 order in `suggestion`.",
  }),
];
