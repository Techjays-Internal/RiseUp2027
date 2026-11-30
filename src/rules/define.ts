// Rule framework. To add a rule: create one file under src/rules/<category>/ that
// `export default defineRule({...})`. It is discovered automatically, appears in the agent's tools,
// the report and `npm run rules`, and can be tuned or switched off in rules.config.json.
import type { MediaRef, PageMetrics } from "../metrics.ts";
import type { Finding, MediaMeasurement, Page, Severity, Snapshot } from "../types.ts";

export type RuleKind = "code" | "ai";
/** media: runs once per photo/video · page: once per page · site: once per portfolio */
export type RuleScope = "media" | "page" | "site";
export type Category = "text" | "cliche" | "media" | "speed" | "structure" | "trust" | "accessibility";

export interface Hit {
  target?: string; // defaults to the media label, "page" or "site"
  slug?: string; // site-scope rules: which page the hit is about (defaults to "(site)")
  message: string;
  severity?: Severity; // override the rule's default for this hit
}

export interface RuleCtx<P> {
  snap: Snapshot;
  params: P;
  page?: Page;
  metrics?: PageMetrics; // page scope (and media scope: metrics of its page)
  media?: MediaRef; // media scope
  m?: MediaMeasurement; // network measurement, when the rule needsNetwork
}

interface Base<P> {
  id: string; // stable, kebab-case, e.g. "media.title-missing"
  name: string; // short human name
  category: Category;
  scope: RuleScope;
  severity: Severity; // default severity
  description: string; // one line, shown to the agent and in the report
  params?: P; // tunable thresholds; overridable in rules.config.json
}

export interface CodeRule<P = any> extends Base<P> {
  kind: "code";
  needsNetwork?: boolean; // only runs inside measure_media
  check: (ctx: RuleCtx<P>) => Hit[] | Hit | null | undefined;
}

export interface AiRule<P = any> extends Base<P> {
  kind: "ai";
  /** What the AI judge should look for. Keep it concrete; it is pasted into the judge prompt. */
  rubric: string;
}

export type Rule<P = any> = CodeRule<P> | AiRule<P>;

export function defineRule<P = Record<string, never>>(rule: Rule<P>): Rule<P> {
  if (!/^[a-z]+\.[a-z0-9-]+$/.test(rule.id)) throw new Error(`Rule id "${rule.id}" must look like "category.kebab-name"`);
  return rule;
}

export type { Finding };
