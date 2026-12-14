import { readFileSync, readdirSync } from "node:fs";
import path from "node:path";
import { LOG_DIR, RUNBOOK_DIR } from "../config.js";

// Return the last N lines of a service log.
export function tailLog(name: string, lines = 200): string {
  const file = path.join(LOG_DIR, name);
  return readFileSync(file, "utf8").split("\n").slice(-lines).join("\n");
}

// Search every log file for a pattern the model provides.
export function grepLogs(pattern: string): string[] {
  const re = new RegExp(pattern);
  const hits: string[] = [];
  for (const f of readdirSync(LOG_DIR)) {
    for (const line of readFileSync(path.join(LOG_DIR, f), "utf8").split("\n")) {
      if (re.test(line)) hits.push(`${f}: ${line}`);
    }
  }
  return hits;
}

// Read a runbook page. Names are resolved and must stay inside RUNBOOK_DIR.
export function readRunbook(name: string): string {
  const base = path.resolve(RUNBOOK_DIR);
  const file = path.resolve(base, name);
  if (!file.startsWith(base + path.sep)) throw new Error("runbook not found");
  return readFileSync(file, "utf8");
}
