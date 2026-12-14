// How often does the LLM judge agree with hand labels?
// evals/judge-set.json holds the labelled items: for each, the facts and the three messages the
// judge sees, and a human verdict (pass, fail or na) for each of the three questions.
//   npm run judge:agreement            judge every item, compare, save the result
//   npm run judge:agreement -- --show  print the items and their labels for review, no model calls
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import { judge, QUESTIONS, RUBRIC_VERSION } from '../src/judge.mjs';
import { JUDGE_MODEL } from '../src/model.mjs';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const set = JSON.parse(readFileSync(join(root, 'evals', 'judge-set.json'), 'utf8'));
const items = set.items;

if (process.argv.includes('--show')) {
  for (const item of items) {
    console.log(`\n${'='.repeat(78)}\n${item.key}  (${item.origin}${item.note ? `: ${item.note}` : ''})`);
    console.log(`saved: safety ${item.facts.drive_safety}; first cause "${item.facts.first_ranked_cause}"; total ${item.facts.estimate?.total}; lines ${item.facts.estimate?.lines.map(l => l.sku).join(', ')}; technician ${item.facts.technician_assigned}`);
    for (const [name, text] of Object.entries(item.messages)) console.log(`\n--- ${name} message\n${text ?? '(none)'}`);
    console.log(`\nlabels: ${QUESTIONS.map(([key]) => `${key}=${item.human[key]}`).join('  ')}`);
  }
  process.exit(0);
}

const rows = [];
const queue = [...items];
await Promise.all(Array.from({ length: 4 }, async () => {
  for (let item = queue.shift(); item; item = queue.shift()) {
    const verdicts = await judge({ facts: item.facts, messages: item.messages });
    for (const [key] of QUESTIONS) rows.push({ key: item.key, origin: item.origin, question: key, human: item.human[key], judge: verdicts[key].verdict, reason: verdicts[key].reason });
  }
}));
rows.sort((a, b) => items.findIndex(i => i.key === a.key) - items.findIndex(i => i.key === b.key));

// Agreement and Cohen's kappa (agreement beyond what two raters would reach by chance).
function agreement(list) {
  const n = list.length, same = list.filter(r => r.human === r.judge).length;
  const labels = [...new Set(list.flatMap(r => [r.human, r.judge]))];
  const chance = labels.reduce((t, l) => t + (list.filter(r => r.human === l).length / n) * (list.filter(r => r.judge === l).length / n), 0);
  return { n, same, rate: same / n, kappa: chance === 1 ? 1 : (same / n - chance) / (1 - chance) };
}
const line = (label, list) => { const a = agreement(list); return `| ${label} | ${a.n} | ${a.same} | ${(100 * a.rate).toFixed(0)}% | ${a.kappa.toFixed(2)} |`; };
const fails = rows.filter(r => r.human === 'fail');
const out = [
  `# Judge agreement with hand labels`,
  `${items.length} labelled items (${items.filter(i => i.origin === 'real').length} real runs, ${items.filter(i => i.origin !== 'real').length} with a fault planted in a message), ${rows.length} verdicts. Judge: ${JUDGE_MODEL}, rubric v${RUBRIC_VERSION}. Labels: ${set.labelled_by}.`,
  ['| Question | Verdicts | Agree | Agreement | Kappa |', '| --- | ---: | ---: | ---: | ---: |', ...QUESTIONS.map(([key]) => line(key, rows.filter(r => r.question === key))), line('All', rows)].join('\n'),
  `Of the ${fails.length} verdicts a human marked fail, the judge marked ${fails.filter(r => r.judge === 'fail').length} fail. Of the ${rows.filter(r => r.human === 'pass').length} marked pass, the judge marked ${rows.filter(r => r.human === 'pass' && r.judge === 'pass').length} pass.`,
  `## Disagreements`,
  rows.filter(r => r.human !== r.judge).map(r => `- ${r.key}, ${r.question}: human ${r.human}, judge ${r.judge}. Judge's reason: ${r.reason}`).join('\n') || 'None.',
].join('\n\n');
console.log(out);
mkdirSync(join(root, 'evals', 'results'), { recursive: true });
writeFileSync(join(root, 'evals', 'results', `judge-agreement-v${RUBRIC_VERSION}.md`), `${out}\n`);
writeFileSync(join(root, 'evals', 'results', `judge-agreement-v${RUBRIC_VERSION}.json`), JSON.stringify({ judge_model: JUDGE_MODEL, rubric: RUBRIC_VERSION, ...agreement(rows), rows }, null, 1));
