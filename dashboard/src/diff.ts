// Minimal unified-diff parser for scan patches (M10-Q4: in-house, no dependency).

export type DiffLineKind = "file" | "hunk" | "add" | "del" | "ctx" | "meta";

export interface DiffLine {
  kind: DiffLineKind;
  text: string;
  /** Line numbers in the old / new file (null where the line doesn't exist there). */
  oldNo: number | null;
  newNo: number | null;
}

const HUNK = /^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@/;

export function parseUnifiedDiff(diff: string): DiffLine[] {
  const out: DiffLine[] = [];
  let oldNo = 0;
  let newNo = 0;
  let inHunk = false;
  const lines = diff.replace(/\r\n/g, "\n").split("\n");
  if (lines.length > 0 && lines[lines.length - 1] === "") lines.pop();
  for (const line of lines) {
    const hunk = HUNK.exec(line);
    if (hunk) {
      oldNo = Number(hunk[1]);
      newNo = Number(hunk[2]);
      inHunk = true;
      out.push({ kind: "hunk", text: line, oldNo: null, newNo: null });
    } else if (!inHunk && (line.startsWith("--- ") || line.startsWith("+++ "))) {
      out.push({ kind: "file", text: line, oldNo: null, newNo: null });
    } else if (!inHunk || line.startsWith("\\")) {
      // "diff --git", "index …" before a hunk, or "\ No newline at end of file"
      if (line.startsWith("diff ")) inHunk = false;
      out.push({ kind: "meta", text: line, oldNo: null, newNo: null });
    } else if (line.startsWith("+")) {
      out.push({ kind: "add", text: line.slice(1), oldNo: null, newNo: newNo++ });
    } else if (line.startsWith("-")) {
      out.push({ kind: "del", text: line.slice(1), oldNo: oldNo++, newNo: null });
    } else if (line.startsWith("diff ")) {
      inHunk = false;
      out.push({ kind: "meta", text: line, oldNo: null, newNo: null });
    } else {
      out.push({ kind: "ctx", text: line.slice(1), oldNo: oldNo++, newNo: newNo++ });
    }
  }
  return out;
}
