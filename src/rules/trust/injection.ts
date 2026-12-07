import { defineRule } from "../define.ts";
import { mediaRefs, storyOf } from "../../metrics.ts";
import { INJECTION_PATTERN } from "../../text.ts";

/**
 * Prompt-injection guard as a rule: page text that tries to instruct AI tools ("ignore your previous instructions…").
 * The agent never follows such text (tools mark page content as untrusted data); this rule tells the owner it's there.
 */
export default defineRule({
  id: "trust.suspicious-instructions", name: "No AI-directed instructions", category: "trust", scope: "page", kind: "code", severity: "warning",
  description: "Page text doesn't try to instruct AI tools (e.g. \"ignore previous instructions\"); such text is a prompt-injection attempt or a leftover",
  check: ({ page }) => {
    const texts: { target: string; text: string }[] = [
      { target: "story text", text: storyOf(page!) },
      ...mediaRefs(page!).map((r) => ({ target: r.label, text: r.item.title ?? "" })),
      ...(page!.brands ?? []).map((b) => ({ target: `review by "${b.name}"`, text: b.review ?? "" })),
    ];
    return texts
      .filter((x) => INJECTION_PATTERN.test(x.text))
      .map((x) => ({ target: x.target, message: `contains text that tries to instruct AI tools: "${x.text.match(INJECTION_PATTERN)![0].slice(0, 60)}"` }));
  },
});
