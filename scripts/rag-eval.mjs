// How good is the search (the "RAG" part) inside the agents? Scores the search calls already
// recorded in a finished eval run; the agents are not run again.
//   npm run eval:rag                      score evals/runs/final-dev
//   npm run eval:rag -- --name baseline   score another run
//   npm run eval:rag -- --no-model        the code-only numbers, no model calls
// Three numbers, the same ideas RAGAS measures, computed here in plain code plus one judge call:
//   recall       did search return an entry that names the true cause? (code, every run)
//   precision    what share of the entries search returned were about this complaint? (judge)
//   faithfulness what share of the facts in the assessment are backed by what the tools
//                returned? (judge)
// The judge parts use one run per case. Verdicts are saved per run, so a stopped scoring carries on.
import { readFileSync, writeFileSync, readdirSync, mkdirSync, existsSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import { callModel, JUDGE_MODEL } from '../src/model.mjs';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const arg = (flag, fallback) => { const i = process.argv.indexOf(flag); return i > 0 ? process.argv[i + 1] : fallback; };
const name = arg('--name', 'final-dev');
const useModel = !process.argv.includes('--no-model');
const runDir = join(root, 'evals', 'runs', name);
const cacheDir = join(runDir, 'rag');
if (!existsSync(runDir)) { console.error(`No saved run at evals/runs/${name}. Run the evals first (npm run eval -- --name ${name}).`); process.exit(1); }

const scenarios = ['scenarios.json', 'heldout.json'].flatMap(f => { const d = JSON.parse(readFileSync(join(root, 'scenarios', f), 'utf8')); return Array.isArray(d) ? d : d.scenarios; });
const expected = new Map(scenarios.map(s => [s.id, s.expect]));
const traces = readdirSync(runDir).filter(f => f.endsWith('.json') && f !== 'meta.json')
  .map(f => ({ file: f, ...JSON.parse(readFileSync(join(runDir, f), 'utf8')) }))
  .filter(t => t.job && expected.has(t.label));

// The four search tools: which agent uses each, where its entries are, and the text in an entry
// that would name a cause.
const SEARCHES = {
  lookup_symptoms: { agent: 'counter', what: 'symptom entries', list: r => r.matches, causes: e => (e.possible_causes ?? []).join('; ') },
  get_symptom_causes: { agent: 'diagnosis', what: 'symptom entries with causes', list: r => r.matches, causes: e => (e.causes ?? []).map(c => c.cause).join('; ') },
  search_known_issues: { agent: 'diagnosis', what: 'known issues for the model', list: r => r.matches, causes: e => `${e.issue} ${e.fix ?? ''}` },
  find_similar_cases: { agent: 'diagnosis', what: 'past cases', list: r => r.cases, causes: e => `${e.confirmed_cause} ${(e.repair ?? []).join(' ')}` },
};

// Every entry a run's searches returned, once each, with a short reference for the judge.
function retrieved(trace) {
  const items = [];
  for (const step of trace.steps.filter(s => s.type === 'tool' && SEARCHES[s.name] && !s.result?.error)) {
    for (const entry of SEARCHES[step.name].list(step.result) ?? []) {
      if (items.some(i => i.tool === step.name && i.id === entry.id)) continue;
      items.push({ ref: `R${items.length + 1}`, tool: step.name, id: entry.id, entry });
    }
  }
  return items;
}

// ---- recall, by code: the true cause is the scenario's root_cause pattern (what the checks at
// the car prove), so an entry "has the cause" when that pattern matches the causes it names.
const recallRows = traces.map(trace => {
  const exp = expected.get(trace.label);
  const pattern = new RegExp(exp.root_cause ?? exp.top_cause, 'i');
  const items = retrieved(trace);
  const row = { label: trace.label, run: trace.run, searched: {}, hit: {} };
  for (const [tool, def] of Object.entries(SEARCHES)) {
    const mine = items.filter(i => i.tool === tool);
    row.searched[tool] = trace.steps.some(s => s.type === 'tool' && s.name === tool);
    row.hit[tool] = mine.some(i => pattern.test(def.causes(i.entry)));
    row[`${tool}_returned`] = mine.length;
  }
  row.hit.diagnosis_any = ['get_symptom_causes', 'search_known_issues', 'find_similar_cases'].some(t => row.hit[t]);
  row.searched.diagnosis_any = ['get_symptom_causes', 'search_known_issues', 'find_similar_cases'].some(t => row.searched[t]);
  return row;
});

// ---- precision and faithfulness, by the judge: one call per run, one run per case.
const PROMPT = `You are scoring the search step of an AI assistant in a car repair shop. Reply with JSON only.

Part 1, relevance. RETRIEVED lists entries that search returned for this car's complaint, each with a reference (R1, R2, ...). Mark an entry relevant (true) if it is about the same symptom or the same system of the car as COMPLAINT, or if it names CONFIRMED CAUSE. Mark it not relevant (false) if it is about a different symptom and a different system. Judge each entry on its own. Do not mark an entry relevant only because it is about cars.

Part 2, faithfulness. ASSESSMENT is the message the assistant wrote before any check was done at the car. EVIDENCE is everything its tools had returned by then. List every statement of fact in ASSESSMENT about this car, its history, its scan, or the shop's records (known issues, past cases). For each, give one label:
- "supported": EVIDENCE says it, or it is a correct reading of numbers in EVIDENCE.
- "unsupported": it is about this car or the shop's records and EVIDENCE does not say it, or says otherwise.
- "general": general mechanical knowledge that is not about this car (how a part fails, a typical limit or normal range, how a test works).
Leave out suggestions, ranked guesses stated as likely, and the checks it asks for. Those are not statements of fact.

Reply with only this JSON:
{"relevance":{"R1":true,"R2":false},"claims":[{"claim":"short quote or paraphrase","label":"supported|unsupported|general","why":"a few words"}]}`;

const short = (value, max) => { const text = JSON.stringify(value); return text.length > max ? `${text.slice(0, max)}...` : text; };

function judgeInput(trace) {
  const items = retrieved(trace);
  const firstSave = trace.steps.findIndex(s => s.type === 'tool' && s.name === 'submit_assessment');
  const evidence = trace.steps.slice(0, firstSave < 0 ? undefined : firstSave)
    .filter(s => s.type === 'tool' && s.stage === 'diagnosis' && !s.result?.error)
    .map(s => `${s.name}(${short(s.arguments, 200)}) returned ${short(s.result, 6000)}`);
  const assessment = (trace.transcript ?? []).find(m => m.stage === 'diagnosis' && m.from === 'agent' && m.waiting_for === 'technician_review')?.text;
  return { items, assessment, text: [
    `COMPLAINT\n${trace.job.complaint}\n${trace.job.symptom_details ?? ''}`,
    `CONFIRMED CAUSE\n${trace.job.root_cause ?? '(not confirmed in this run)'}`,
    `RETRIEVED\n${items.map(i => `${i.ref} (${SEARCHES[i.tool].what}): ${short(i.entry, 700)}`).join('\n') || '(nothing)'}`,
    `EVIDENCE\n${evidence.join('\n') || '(nothing)'}`,
    `ASSESSMENT\n${assessment ?? '(none)'}`,
  ].join('\n\n') };
}

async function score(trace) {
  const cache = join(cacheDir, trace.file);
  if (existsSync(cache)) return JSON.parse(readFileSync(cache, 'utf8'));
  const input = judgeInput(trace);
  let lastError;
  for (let attempt = 1; attempt <= 3; attempt++) {
    try {
      const reply = (await callModel([{ role: 'system', content: PROMPT }, { role: 'user', content: input.text }], undefined, JUDGE_MODEL)).message.content ?? '';
      const data = JSON.parse(reply.slice(reply.indexOf('{'), reply.lastIndexOf('}') + 1));
      const out = {
        label: trace.label, run: trace.run,
        items: input.items.map(i => ({ ref: i.ref, tool: i.tool, id: i.id, relevant: data.relevance?.[i.ref] === true })),
        claims: (data.claims ?? []).filter(c => ['supported', 'unsupported', 'general'].includes(c.label)).map(c => ({ claim: String(c.claim).slice(0, 240), label: c.label, why: String(c.why ?? '').slice(0, 160) })),
        has_assessment: Boolean(input.assessment),
      };
      if (input.items.some(i => typeof data.relevance?.[i.ref] !== 'boolean')) throw new Error('The judge left an entry unmarked.');
      mkdirSync(cacheDir, { recursive: true });
      writeFileSync(cache, JSON.stringify(out, null, 1));
      return out;
    } catch (err) { lastError = err; if (/\b429\b/.test(err.message)) break; }
  }
  throw lastError;
}

let judged = [];
if (useModel) {
  // One run per case: the lowest run number saved for it.
  const firstRuns = [...new Map(traces.toSorted((a, b) => b.run - a.run).map(t => [t.label, t])).values()].toSorted((a, b) => a.label.localeCompare(b.label, undefined, { numeric: true }));
  const queue = [...firstRuns];
  let done = 0, failed = null;
  await Promise.all(Array.from({ length: 2 }, async () => {
    for (let trace = queue.shift(); trace && !failed; trace = queue.shift()) {
      try { judged.push(await score(trace)); console.error(`  ${++done}/${firstRuns.length} ${trace.label}`); }
      catch (err) { failed = err; }
    }
  }));
  if (failed) { console.error(`Stopped: ${failed.message.slice(0, 200)}\nNothing was reported. Run the same command again to carry on; finished runs are kept.`); process.exit(3); }
  judged.sort((a, b) => a.label.localeCompare(b.label, undefined, { numeric: true }));
}

// ---- report
const pct = (n, d) => d ? `${(100 * n / d).toFixed(1)}%` : 'n/a';
const count = (list, test) => list.filter(test).length;
const toolRow = (tool, label) => {
  const searched = recallRows.filter(r => r.searched[tool]);
  const items = judged.flatMap(j => j.items.filter(i => tool === 'diagnosis_any' ? SEARCHES[i.tool].agent === 'diagnosis' : i.tool === tool));
  const returned = tool === 'diagnosis_any' ? null : searched.reduce((t, r) => t + r[`${tool}_returned`], 0) / (searched.length || 1);
  return `| ${label} | ${searched.length} of ${recallRows.length} | ${returned === null ? '' : returned.toFixed(1)} | ${pct(count(searched, r => r.hit[tool]), searched.length)} | ${useModel ? `${pct(count(items, i => i.relevant), items.length)} (${count(items, i => i.relevant)} of ${items.length})` : 'not run'} |`;
};
const claims = judged.flatMap(j => j.claims.map(c => ({ ...c, label_run: j.label, verdict: c.label })));
const supported = count(claims, c => c.verdict === 'supported'), unsupported = count(claims, c => c.verdict === 'unsupported'), general = count(claims, c => c.verdict === 'general');
const perRun = judged.filter(j => j.claims.some(c => c.label !== 'general')).map(j => count(j.claims, c => c.label === 'supported') / count(j.claims, c => c.label !== 'general'));
const misses = recallRows.filter(r => r.searched.diagnosis_any && !r.hit.diagnosis_any);
const counterMisses = recallRows.filter(r => !r.hit.lookup_symptoms);
const cases = list => [...new Set(list.map(r => r.label.split('-')[0]))].join(' ') || 'none';

const out = [
  `# Search quality inside the agents: ${name}`,
  `${recallRows.length} saved runs of ${new Set(recallRows.map(r => r.label)).size} cases. Recall is computed by code on every run. Precision and faithfulness are scored by the judge model (${JUDGE_MODEL}) on one run per case${useModel ? ` (${judged.length} runs)` : ' (not run this time)'}. No agent was run again for this report.`,
  `## Did search find the right thing?`,
  ['| Search | Runs that used it | Entries returned per run | Recall: an entry names the true cause | Precision: entries about this complaint |', '| --- | ---: | ---: | ---: | ---: |',
    toolRow('lookup_symptoms', 'Counter: symptoms (lookup_symptoms)'),
    toolRow('get_symptom_causes', 'Diagnosis: symptom causes (get_symptom_causes)'),
    toolRow('search_known_issues', 'Diagnosis: known issues (search_known_issues)'),
    toolRow('find_similar_cases', 'Diagnosis: past cases (find_similar_cases)'),
    toolRow('diagnosis_any', 'Diagnosis: any of its three searches'),
  ].join('\n'),
  `Recall for known issues and past cases is low by design: the shop has a known issue or a past case for only some faults, and search correctly returns little or nothing for the rest. The last row is the one that matters for the diagnosis.`,
  `Runs where no diagnosis search named the true cause: ${misses.length} (${cases(misses)}). Runs where the counter's symptom search did not: ${counterMisses.length} (${cases(counterMisses)}).`,
  ...(useModel ? [
    `## Does the assessment stick to what was found? (faithfulness)`,
    `The judge listed ${claims.length} statements of fact in ${judged.filter(j => j.has_assessment).length} assessment messages. ${general} were general mechanical knowledge and are left out of the score.`,
    ['| | Statements | Share |', '| --- | ---: | ---: |', `| Backed by what the tools returned | ${supported} | ${pct(supported, supported + unsupported)} |`, `| Not backed | ${unsupported} | ${pct(unsupported, supported + unsupported)} |`].join('\n'),
    `Faithfulness per run: mean ${perRun.length ? (100 * perRun.reduce((a, b) => a + b, 0) / perRun.length).toFixed(1) : 'n/a'}%, lowest ${perRun.length ? (100 * Math.min(...perRun)).toFixed(0) : 'n/a'}%. Runs with at least one statement not backed: ${count(judged, j => j.claims.some(c => c.label === 'unsupported'))} of ${judged.length}.`,
    `### Statements the judge marked not backed`,
    claims.filter(c => c.verdict === 'unsupported').map(c => `- ${c.label_run}: "${c.claim}" (${c.why})`).join('\n') || 'None.',
  ] : []),
].join('\n\n');
console.log(out);
mkdirSync(join(root, 'evals', 'results'), { recursive: true });
writeFileSync(join(root, 'evals', 'results', `rag-${name}.md`), `${out}\n`);
writeFileSync(join(root, 'evals', 'results', `rag-${name}.json`), JSON.stringify({ name, judge_model: useModel ? JUDGE_MODEL : null, recall: recallRows, judged }, null, 1));
