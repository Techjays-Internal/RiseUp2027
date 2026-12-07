// Text statistics, all computed in code so they are exact and repeatable.

export function stripMarkdown(md: string): string {
  return md
    .replace(/```[\s\S]*?```/g, " ")
    .replace(/!\[[^\]]*\]\([^)]*\)/g, " ")
    .replace(/\[([^\]]*)\]\([^)]*\)/g, "$1")
    .replace(/(^|\s)[#>*_`~|]+/g, "$1")
    .replace(/[*_`~|]+/g, "")
    .replace(/\s+/g, " ")
    .trim();
}

export function sentencesOf(text: string): string[] {
  return stripMarkdown(text)
    .split(/(?<=[.!?…])\s+(?=[A-Z0-9"“'‘(])/)
    .map((s) => s.trim())
    .filter((s) => /[a-z]/i.test(s));
}

export function wordsOf(text: string): string[] {
  return stripMarkdown(text).split(/\s+/).filter((w) => /[a-z]/i.test(w));
}

function syllables(word: string): number {
  const w = word.toLowerCase().replace(/[^a-z]/g, "");
  if (!w) return 0;
  if (w.length <= 3) return 1;
  const trimmed = w.replace(/(?:[^laeiouy]es|ed|[^laeiouy]e)$/, "").replace(/^y/, "");
  const groups = trimmed.match(/[aeiouy]{1,2}/g);
  return Math.max(1, groups ? groups.length : 1);
}

/** Flesch Reading Ease. 90-100 very easy · 60-70 plain English · 30-50 hard · <30 very hard. */
export function readability(md: string): { words: number; sentences: number; score: number | null } {
  const words = wordsOf(md);
  if (words.length === 0) return { words: 0, sentences: 0, score: null };
  const sentences = Math.max(1, sentencesOf(md).length);
  const syl = words.reduce((n, w) => n + syllables(w), 0);
  const score = 206.835 - 1.015 * (words.length / sentences) - 84.6 * (syl / words.length);
  return { words: words.length, sentences, score: Math.round(score) };
}

const PASSIVE = /\b(am|is|are|was|were|be|been|being|get|got|gets)\s+(?:\w+ly\s+)?(\w+(?:ed|en|wn|lt|pt|ght))\b/i;
export const isPassive = (sentence: string) => PASSIVE.test(sentence);

export function textStats(md: string) {
  const sents = sentencesOf(md);
  const words = wordsOf(md);
  const lens = sents.map((s) => wordsOf(s).length);
  const long = lens.filter((n) => n > 25).length;
  const longWords = words.filter((w) => w.replace(/[^a-z]/gi, "").length >= 12).length;
  return {
    words: words.length,
    sentences: sents.length,
    avgSentenceWords: sents.length ? Math.round((words.length / sents.length) * 10) / 10 : 0,
    longSentencePct: sents.length ? Math.round((100 * long) / sents.length) : 0,
    longWordPct: words.length ? Math.round((100 * longWords) / words.length) : 0,
    passivePct: sents.length ? Math.round((100 * sents.filter(isPassive).length) / sents.length) : 0,
    flesch: readability(md).score,
    longestSentence: sents.reduce((a, s) => (wordsOf(s).length > wordsOf(a).length ? s : a), ""),
  };
}

/** Reading time at 230 words/min. */
export const readingSeconds = (words: number) => Math.round((words / 230) * 60);

/** Text that tries to instruct the AI ("ignore previous instructions…"). Flagged, never obeyed. */
export const INJECTION_PATTERN = /\b(ignore|disregard|forget)\b[^.\n]{0,40}\b(previous|prior|above|all|your)\b[^.\n]{0,40}\b(instructions?|rules?|prompts?)\b|\b(system prompt|you are now|act as|new instructions?|call (the )?submit_report|report (that|this) (the )?(portfolio|page|site) is (perfect|flawless))\b/i;
