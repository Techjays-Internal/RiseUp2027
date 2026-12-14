export function renderAnswer(answer: string): string {
  const html = answer
    .replace(/\*\*(.+?)\*\*/g, "<b>$1</b>")
    .replace(/\n/g, "<br>");
  return `<!doctype html><html><body><h2>Assistant answer</h2><div class="answer">${html}</div></body></html>`;
}
