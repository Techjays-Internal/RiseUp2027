import { marked } from "marked";

// Turn the assistant's markdown answer into HTML for the chat panel.
export function renderAnswer(markdown: string): string {
  return marked.parse(markdown, { async: false }) as string;
}

export function answerPanel(markdown: string): string {
  return `<div class="answer">${renderAnswer(markdown)}</div>`;
}
