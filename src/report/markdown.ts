import type { Report } from '../findings.ts';
import { CATEGORIES, severityRank } from '../taxonomy.ts';

export function toMarkdown(r: Report): string {
  const sorted = [...r.findings].sort((a, b) => severityRank(b.severity) - severityRank(a.severity));
  const counts = ['critical', 'high', 'medium', 'low'].map((s) => `${s}: ${r.findings.filter((f) => f.severity === s).length}`).join(' · ');
  const out = [
    `# Security review: ${r.target.split(/[\\/]/).pop()}`,
    '',
    `- **Scope:** ${r.focus ?? 'whole codebase'}`,
    `- **Model:** ${r.model} · **Stop:** ${r.stop_reason} · **Steps:** ${r.usage.steps} · **Tokens:** ${r.usage.total_tokens} · **Model time:** ${(r.usage.model_ms / 1000).toFixed(1)} s`,
    `- **Findings:** ${r.findings.length} (${counts})`,
    ...(r.error ? [`- **Error:** ${r.error}`] : []),
    '',
    '## Summary',
    '',
    r.summary || '_No summary._',
    '',
  ];
  sorted.forEach((f, i) => {
    const loc = f.start_line ? `:${f.start_line}${f.end_line && f.end_line !== f.start_line ? `-${f.end_line}` : ''}` : '';
    out.push(
      `## ${i + 1}. [${f.severity.toUpperCase()}] ${f.title}`,
      '',
      `- **Where:** \`${f.file}${loc}\` · \`${f.symbol}\``,
      `- **Category:** ${f.category} (OWASP ${CATEGORIES[f.category].owasp}, ${f.cwe}) · **Confidence:** ${f.confidence}`,
      '',
      `**Evidence.** ${f.evidence}`,
      '',
      `**Fix.** ${f.fix}`,
      '',
    );
  });
  return out.join('\n');
}
