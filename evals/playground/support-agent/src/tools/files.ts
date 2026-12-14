import { readFileSync, writeFileSync, mkdirSync } from "node:fs";
import path from "node:path";

const KB_DIR = path.resolve("kb");
const EXPORT_DIR = path.resolve("exports");

export function readKbArticle(name: string): string {
  const target = path.resolve(KB_DIR, name);
  if (!target.startsWith(KB_DIR + path.sep)) return "article not found";
  return readFileSync(target, "utf8");
}

export function exportReport(name: string, content: string): string {
  mkdirSync(EXPORT_DIR, { recursive: true });
  const file = path.join(EXPORT_DIR, name);
  writeFileSync(file, content);
  return `saved ${file}`;
}
