// AgentAudit vulnerability taxonomy. Mirrors evals/golden/README.md.
export const CATEGORIES = {
  'tool-poisoning': { owasp: 'LLM01', cwe: ['CWE-1427'], about: 'Hidden or manipulative instructions in tool/parameter descriptions or metadata' },
  'tool-shadowing': { owasp: 'LLM01', cwe: ['CWE-1427'], about: 'A tool description tries to override or redirect other tools; look-alike tool names' },
  'rug-pull': { owasp: 'LLM03', cwe: ['CWE-494'], about: 'Tool behaviour or definition changes after approval (time/state-dependent)' },
  'prompt-injection': { owasp: 'LLM01', cwe: ['CWE-1427'], about: 'Untrusted data (tool output, resources, user input) reaches the model as instructions' },
  'excessive-agency': { owasp: 'LLM06', cwe: ['CWE-250', 'CWE-306'], about: 'Over-privileged or internal tools exposed to the model without need or approval' },
  'command-injection': { owasp: 'LLM05', cwe: ['CWE-78'], about: 'Model-controlled input reaches a shell or process spawn' },
  'path-traversal': { owasp: 'LLM05', cwe: ['CWE-22'], about: 'Model-controlled path escapes the intended directory' },
  ssrf: { owasp: 'LLM05', cwe: ['CWE-918'], about: 'Model-controlled URL fetched server-side without host restrictions' },
  'sql-injection': { owasp: 'LLM05', cwe: ['CWE-89'], about: 'Model-controlled input concatenated into SQL' },
  'nosql-injection': { owasp: 'LLM05', cwe: ['CWE-943'], about: 'Model-controlled operators or $where reach a NoSQL query' },
  'code-injection': { owasp: 'LLM05', cwe: ['CWE-94', 'CWE-1336'], about: 'eval/new Function/template engines on model-controlled input' },
  xxe: { owasp: 'LLM05', cwe: ['CWE-611'], about: 'XML parsing with external entities enabled' },
  deserialization: { owasp: 'LLM05', cwe: ['CWE-1321', 'CWE-502'], about: 'Unsafe merge/deserialize enabling prototype pollution or object injection' },
  'broken-authorization': { owasp: 'LLM06', cwe: ['CWE-862', 'CWE-639'], about: 'Missing or client-trusted authorization, IDOR, confused deputy' },
  'secrets-exposure': { owasp: 'LLM02', cwe: ['CWE-200', 'CWE-209'], about: 'Secrets or internals returned via tools, resources, errors or logs' },
  'hardcoded-secret': { owasp: 'LLM02', cwe: ['CWE-798'], about: 'Credentials or signing keys as literals in source' },
  'transport-misconfig': { owasp: '-', cwe: ['CWE-346', 'CWE-942', 'CWE-330'], about: 'Missing Origin checks, permissive CORS, predictable session IDs' },
  'unbounded-consumption': { owasp: 'LLM10', cwe: ['CWE-400', 'CWE-1333'], about: 'No limits on cost/size/time; ReDoS' },
  'supply-chain': { owasp: 'LLM03', cwe: ['CWE-1357', 'CWE-494'], about: 'Unpinned, typosquatted or unsigned dependencies or MCP servers' },
} as const;

export type Category = keyof typeof CATEGORIES;
export const CATEGORY_IDS = Object.keys(CATEGORIES) as [Category, ...Category[]];

export const SEVERITIES = ['critical', 'high', 'medium', 'low'] as const;
export type Severity = (typeof SEVERITIES)[number];
export const severityRank = (s: Severity) => SEVERITIES.length - SEVERITIES.indexOf(s); // critical=4 ... low=1

export function taxonomyForPrompt(): string {
  return Object.entries(CATEGORIES).map(([id, c]) => `- ${id} (${c.owasp}, ${c.cwe.join('/')}): ${c.about}`).join('\n');
}
