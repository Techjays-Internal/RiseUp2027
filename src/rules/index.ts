// Rule registry: auto-discovers every rule file under src/rules/** and applies rules.config.json.
// A rule file default-exports one rule or an array of rules (see define.ts).
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { dirname, join, relative } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import type { Rule } from "./define.ts";

const HERE = dirname(fileURLToPath(import.meta.url));
const NOT_RULES = new Set(["define.ts", "index.ts", "engine.ts", "lexicon.ts"]);

function ruleFiles(dir: string): string[] {
  return readdirSync(dir, { withFileTypes: true }).flatMap((d) =>
    d.isDirectory() ? ruleFiles(join(dir, d.name)) : d.name.endsWith(".ts") && !NOT_RULES.has(d.name) ? [join(dir, d.name)] : [],
  );
}

interface RuleOverride { enabled?: boolean; severity?: Rule["severity"]; params?: Record<string, unknown> }
interface RulesConfig { disabledCategories?: string[]; rules?: Record<string, RuleOverride> }

export const CONFIG_PATH = join(HERE, "..", "..", "rules.config.json");

function loadConfig(): RulesConfig {
  return existsSync(CONFIG_PATH) ? JSON.parse(readFileSync(CONFIG_PATH, "utf8")) : {};
}

async function discover(): Promise<{ rule: Rule; file: string }[]> {
  const out: { rule: Rule; file: string }[] = [];
  for (const file of ruleFiles(HERE).sort()) {
    const mod = await import(pathToFileURL(file).href);
    const exported = mod.default;
    for (const rule of Array.isArray(exported) ? exported : exported ? [exported] : []) out.push({ rule, file: relative(join(HERE, "..", ".."), file) });
  }
  const ids = new Map<string, string>();
  for (const { rule, file } of out) {
    if (ids.has(rule.id)) throw new Error(`Duplicate rule id "${rule.id}" in ${file} and ${ids.get(rule.id)}`);
    ids.set(rule.id, file);
  }
  return out;
}

const discovered = await discover();
const config = loadConfig();
for (const id of Object.keys(config.rules ?? {})) {
  if (!discovered.some((d) => d.rule.id === id)) console.warn(`rules.config.json: unknown rule id "${id}" (ignored)`);
}

/** Every rule with config applied: params merged, severity overridden, disabled flag. */
export const ALL_RULES = discovered.map(({ rule, file }) => {
  const o = config.rules?.[rule.id] ?? {};
  const enabled = o.enabled ?? !(config.disabledCategories ?? []).includes(rule.category);
  return { ...rule, file, enabled, severity: o.severity ?? rule.severity, params: { ...(rule.params ?? {}), ...(o.params ?? {}) } } as Rule & { file: string; enabled: boolean };
});

export const RULES = ALL_RULES.filter((r) => r.enabled);
export const ruleById = (id: string) => ALL_RULES.find((r) => r.id === id);
