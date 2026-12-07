// Rule registry: every rule file under src/rules/** (listed in registry.generated.ts by
// scripts/gen-registry.ts) with rules.config.json applied. A rule file default-exports one rule or an array.
import config from "../../rules.config.json" with { type: "json" };
import type { Rule } from "./define.ts";
import { RULE_MODULES } from "./registry.generated.ts";

interface RuleOverride { enabled?: boolean; severity?: Rule["severity"]; params?: Record<string, unknown> }
interface RulesConfig { disabledCategories?: string[]; rules?: Record<string, RuleOverride> }
const CONFIG = config as RulesConfig;

const discovered = RULE_MODULES.flatMap(({ file, exported }) => (Array.isArray(exported) ? exported : [exported]).map((rule) => ({ rule, file })));

const ids = new Map<string, string>();
for (const { rule, file } of discovered) {
  if (ids.has(rule.id)) throw new Error(`Duplicate rule id "${rule.id}" in ${file} and ${ids.get(rule.id)}`);
  ids.set(rule.id, file);
}
for (const id of Object.keys(CONFIG.rules ?? {})) {
  if (!ids.has(id)) console.warn(`rules.config.json: unknown rule id "${id}" (ignored)`);
}

/** Every rule with config applied: params merged, severity overridden, disabled flag. */
export const ALL_RULES = discovered.map(({ rule, file }) => {
  const o = CONFIG.rules?.[rule.id] ?? {};
  const enabled = o.enabled ?? !(CONFIG.disabledCategories ?? []).includes(rule.category);
  return { ...rule, file, enabled, severity: o.severity ?? rule.severity, params: { ...(rule.params ?? {}), ...(o.params ?? {}) } } as Rule & { file: string; enabled: boolean };
});

export const RULES = ALL_RULES.filter((r) => r.enabled);
export const ruleById = (id: string) => ALL_RULES.find((r) => r.id === id);
