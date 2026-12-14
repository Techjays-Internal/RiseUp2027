// Small web server for the demo UI. No framework: node:http serving ui/ and a JSON API
// that drives the same agents the terminal chat and the scenario runner use.
//   npm run ui   ->  http://127.0.0.1:4173
import http from 'node:http';
import { readFile } from 'node:fs/promises';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join, extname, normalize } from 'node:path';
import { startSession, unfinished } from './agents.mjs';
import { runTurn, newTrace, saveTrace, totals, MODEL, LOOP, savedTranscript, forgetConversations, waitingForReview } from './loop.mjs';
import { readJobs, resetState, recordTechnicianReview, runTool, decideLine, closeJob, memoryStats, shopInfo } from './tools.mjs';
import { vectorSearchOn } from './db.mjs';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const uiDir = join(root, 'ui');
const PORT = Number(process.env.UI_PORT ?? 4173);
const scenarios = JSON.parse(readFileSync(join(root, 'scenarios', 'scenarios.json'), 'utf8'));
const demos = scenarios.map(s => ({
  id: s.id,
  opening: s.customer.opening,
  phone: s.customer.facts.map(f => f.match(/\+91 [\d ]+/)?.[0]).find(Boolean) ?? null,
  hints: s.customer.facts.filter(f => !/phone number/.test(f)),
  technician: s.mechanic.results,
}));

// One conversation per key ("intake:<id>", "diagnosis:JOB-1", "estimate:JOB-1"), kept in memory.
const sessions = new Map();
const busy = new Set();
function conversation(key, agentName) {
  if (!sessions.has(key)) {
    const session = startSession(agentName);
    session.thread = key; // the saved conversation in the graph's checkpoints
    if (agentName !== 'counter') session.jobId = key.slice(key.indexOf(':') + 1);
    sessions.set(key, { session, trace: newTrace(`ui-${key.replace(/[^\w-]/g, '-')}`), transcript: [] });
  }
  return sessions.get(key);
}

async function turn(conv, who, text) {
  const before = conv.trace.steps.length;
  conv.transcript.push({ from: who, text });
  const { reply, stopped, waiting } = await runTurn(conv.session, text, conv.trace);
  const tools = conv.trace.steps.slice(before).filter(s => s.type === 'tool').map(s => ({ name: s.name, ok: !s.result?.error }));
  // Past jobs the agent pulled from memory this turn, so the screen can show what it looked at.
  const cases = conv.trace.steps.slice(before).filter(s => s.type === 'tool' && s.name === 'find_similar_cases').flatMap(s => s.result?.cases ?? []);
  conv.transcript.push({ from: 'agent', text: reply, tools, stopped, ...(cases.length ? { cases } : {}), ...(waiting ? { waiting: true } : {}) });
  await saveTrace(conv.trace);
}

function state() {
  const jobs = readJobs();
  const scans = Object.fromEntries(jobs.map(j => [j.id, runTool('read_obd_scan', { job_id: j.id }, ['read_obd_scan'])]));
  const transcripts = Object.fromEntries([...sessions].map(([key, c]) => [key, c.transcript]));
  const usage = [...sessions.values()].map(c => totals(c.trace)).reduce((a, t) => ({ model_calls: a.model_calls + t.model_calls, tool_calls: a.tool_calls + t.tool_calls, tokens: a.tokens + t.prompt_tokens + t.completion_tokens }), { model_calls: 0, tool_calls: 0, tokens: 0 });
  return { shop: { name: shopInfo().name.replace(' (synthetic)', ''), today: shopInfo().today }, model: MODEL, loop: LOOP, jobs, scans, transcripts, usage, demos, busy: [...busy], memory: { ...memoryStats(), vector_search: vectorSearchOn() } };
}

// The agent's summary is not trusted: check the job, and ask again (twice at most) for what is missing.
async function finish(conv, agentName, id) {
  for (let tries = 0; tries < 2; tries++) {
    const missing = unfinished(agentName, readJobs().find(j => j.id === id));
    if (!missing) return;
    await turn(conv, 'runner', missing);
  }
}

async function chat({ stage, id, text }) {
  const key = `${stage}:${id}`;
  if (busy.has(key)) return { error: 'The agent is still working on the previous message.' };
  busy.add(key);
  try {
    if (stage === 'intake') {
      if (!text?.trim()) return { error: 'Type a message first.' };
      await turn(conversation(key, 'counter'), 'technician', text.trim());
    } else if (stage === 'diagnosis') {
      const conv = conversation(key, 'diagnosis');
      if (!conv.transcript.length || !readJobs().find(j => j.id === id)?.assessment) {
        if (!conv.transcript.length) await turn(conv, 'technician', `Start diagnosis for ${id}.`);
        await finish(conv, 'diagnosis', id);
      }
      else {
        if (!text?.trim()) return { error: 'Type your review first.' };
        if (LOOP === 'raw') recordTechnicianReview(id, text.trim()); // on LangGraph the review node records the sign-off when it resumes
        await turn(conv, 'technician', text.trim());
      }
    } else if (stage === 'estimate') {
      const conv = conversation(key, 'estimate');
      await turn(conv, 'technician', `Build the estimate for ${id}.`);
      await finish(conv, 'estimate', id);
    } else return { error: `Unknown stage ${stage}.` };
    return state();
  } finally {
    busy.delete(key);
  }
}

const TYPES = { '.html': 'text/html; charset=utf-8', '.css': 'text/css', '.js': 'text/javascript', '.svg': 'image/svg+xml', '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp' };
const send = (res, status, body, type = 'application/json') => { res.writeHead(status, { 'Content-Type': type, 'Cache-Control': 'no-store' }); res.end(typeof body === 'string' || Buffer.isBuffer(body) ? body : JSON.stringify(body)); };

const server = http.createServer(async (req, res) => {
  try {
    const url = new URL(req.url, 'http://localhost');
    if (req.method === 'GET' && url.pathname === '/api/state') return send(res, 200, state());
    if (req.method === 'POST' && url.pathname === '/api/reset') { resetState(); sessions.clear(); forgetConversations(); return send(res, 200, state()); }
    if (req.method === 'POST' && ['/api/chat', '/api/decision', '/api/close'].includes(url.pathname)) {
      let raw = '';
      for await (const chunk of req) { raw += chunk; if (raw.length > 100_000) return send(res, 413, { error: 'Message too long.' }); }
      const body = JSON.parse(raw || '{}');
      // Decisions and closing are technician actions handled in code; only /api/chat calls the model.
      let result;
      if (url.pathname === '/api/chat') result = await chat(body);
      else {
        const done = url.pathname === '/api/decision' ? decideLine(body.id, body.sku, body.decision) : closeJob(body.id, body);
        result = done.error ? done : { ...state(), notice: done.notice ?? null };
      }
      return send(res, result.error ? 400 : 200, result);
    }
    if (req.method === 'GET') {
      const file = normalize(join(uiDir, url.pathname === '/' ? 'index.html' : url.pathname));
      if (!file.startsWith(uiDir)) return send(res, 403, 'Forbidden', 'text/plain');
      return send(res, 200, await readFile(file), TYPES[extname(file)] ?? 'application/octet-stream');
    }
    send(res, 404, { error: 'Not found.' });
  } catch (err) {
    send(res, err.code === 'ENOENT' ? 404 : 500, { error: err.code === 'ENOENT' ? 'Not found.' : err.message });
  }
});

// After a restart, pick the diagnosis and estimate conversations back up from the checkpoints.
for (const job of readJobs()) for (const agentName of ['diagnosis', 'estimate']) {
  const key = `${agentName}:${job.id}`;
  const transcript = (await savedTranscript(key)).filter(m => !(m.from !== 'agent' && /^(No assessment is saved|No estimate is saved|The estimate is saved but)/.test(m.text)));
  if (!transcript.length) continue;
  if (await waitingForReview(key)) transcript.at(-1).waiting = true;
  conversation(key, agentName).transcript = transcript;
}

server.listen(PORT, '127.0.0.1', () => console.log(`${shopInfo().name}: http://127.0.0.1:${PORT}  (model ${MODEL}, loop ${LOOP})`));
