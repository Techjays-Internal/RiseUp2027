import { defineRule } from "../define.ts";
import { storyOf } from "../../metrics.ts";
import { sentencesOf, stripMarkdown, textStats, wordsOf } from "../../text.ts";

export default [
  defineRule({
    id: "text.story-missing", name: "Story present", category: "text", scope: "page", kind: "code", severity: "error",
    params: { minWords: 25 },
    description: "Every project page has a story text block (at least 25 words) so a client knows what they're looking at",
    check: ({ metrics, params }) =>
      metrics!.words < params.minWords ? { target: "page", message: metrics!.words === 0 ? "no story text block" : `story text is only ${metrics!.words} words` } : null,
  }),
  defineRule({
    id: "text.readability", name: "Ease of reading", category: "text", scope: "page", kind: "code", severity: "warning",
    params: { minFlesch: 50, minWords: 25 },
    description: "Story text is easy to read (Flesch reading ease ≥ 50; 60-70 is plain English)",
    check: ({ metrics, params }) =>
      metrics!.words >= params.minWords && metrics!.flesch !== null && metrics!.flesch < params.minFlesch
        ? { target: "story text", message: `reading ease ${metrics!.flesch} (hard to read; aim for ${params.minFlesch}+). Avg ${metrics!.avgSentenceWords} words/sentence, ${metrics!.longWordPct}% long words` }
        : null,
  }),
  defineRule({
    id: "text.long-sentences", name: "Sentence length", category: "text", scope: "page", kind: "code", severity: "warning",
    params: { maxPct: 25, wordsPerLong: 25 },
    description: "Few sentences run past 25 words",
    check: ({ page, metrics, params }) => {
      if (metrics!.sentences < 2 || metrics!.longSentencePct <= params.maxPct) return null;
      const longest = textStats(storyOf(page!)).longestSentence;
      return { target: "story text", message: `${metrics!.longSentencePct}% of sentences are over ${params.wordsPerLong} words. Longest: "${longest.slice(0, 120)}${longest.length > 120 ? "…" : ""}"` };
    },
  }),
  defineRule({
    id: "text.passive-voice", name: "Active voice", category: "text", scope: "page", kind: "code", severity: "info",
    params: { maxPct: 30, minSentences: 3 },
    description: "Story is told actively (\"we filmed\") more than passively (\"was filmed\")",
    check: ({ metrics, params }) =>
      metrics!.sentences >= params.minSentences && metrics!.passivePct > params.maxPct
        ? { target: "story text", message: `${metrics!.passivePct}% of sentences are passive` }
        : null,
  }),
  defineRule({
    id: "text.weak-opener", name: "Opening line", category: "text", scope: "page", kind: "code", severity: "info",
    description: "The story's first sentence hooks the reader; it is also the page's search/social description (first 160 characters)",
    check: ({ page }) => {
      const first = sentencesOf(storyOf(page!))[0];
      if (!first) return null;
      if (/^(this is|this was|here (is|are)|welcome|in this (project|post|page)|these are|below (is|are)|check out|hi\b|hello\b)/i.test(first))
        return { target: "first sentence", message: `opens with a filler phrase: "${first.slice(0, 80)}"` };
      if (wordsOf(first).length < 5) return { target: "first sentence", message: `first sentence is very short ("${first}"); it doubles as the page's search description` };
      return null;
    },
  }),
  defineRule({
    id: "text.repeated-words", name: "Word variety", category: "text", scope: "page", kind: "code", severity: "info",
    params: { maxRepeats: 4, minWordLength: 5 },
    description: "No distinctive word is overused in the story (e.g. 'beautiful' five times)",
    check: ({ page, params }) => {
      const STOP = new Set(["about", "after", "their", "there", "which", "would", "these", "those", "where", "while", "other", "could", "every", "first", "through"]);
      const counts = new Map<string, number>();
      for (const w of wordsOf(stripMarkdown(storyOf(page!))).map((x) => x.toLowerCase().replace(/[^a-z]/g, ""))) {
        if (w.length >= params.minWordLength && !STOP.has(w)) counts.set(w, (counts.get(w) ?? 0) + 1);
      }
      const over = [...counts].filter(([, n]) => n > params.maxRepeats).map(([w, n]) => `"${w}" ×${n}`);
      return over.length ? { target: "story text", message: `overused: ${over.join(", ")}` } : null;
    },
  }),
  defineRule({
    id: "text.call-to-action", name: "Call to action", category: "trust", scope: "page", kind: "code", severity: "info",
    description: "Project pages invite the visitor to get in touch (book, contact, enquire, DM, email)",
    check: ({ page }) =>
      /\b(book|contact|get in touch|enquir|inquir|reach out|dm me|email me|write to|let's talk|lets talk|hire|available for)\w*/i.test(storyOf(page!))
        ? null
        : { target: "page", message: "no invitation to get in touch on this page" },
  }),
  defineRule({
    id: "text.shouting", name: "Calm tone", category: "text", scope: "page", kind: "code", severity: "info",
    description: "No ALL-CAPS words, '!!!' or emoji overload in the story",
    check: ({ page }) => {
      const s = stripMarkdown(storyOf(page!));
      const caps = (s.match(/\b[A-Z]{4,}\b/g) ?? []).filter((w) => !/^(HDR|RAW|DSLR|GOPRO|NYC|USA|UAE|HTML)$/.test(w));
      const bangs = (s.match(/!{2,}/g) ?? []).length;
      const emoji = (s.match(/\p{Extended_Pictographic}/gu) ?? []).length;
      const parts = [caps.length >= 2 && `${caps.length} ALL-CAPS words`, bangs && `${bangs}× "!!"`, emoji > 3 && `${emoji} emoji`].filter(Boolean);
      return parts.length ? { target: "story text", message: parts.join(", ") } : null;
    },
  }),
];
