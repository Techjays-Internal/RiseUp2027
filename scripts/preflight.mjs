// Checks everything AgentAudit needs before a run, and says how to fix what's missing.
//   npm run preflight            no model call (uses no allowance)
//   npm run preflight -- --live  also sends one tiny chat request through SubAPI
import { execFileSync } from 'node:child_process';
import { existsSync, readFileSync } from 'node:fs';
import path from 'node:path';

const root = path.resolve(import.meta.dirname, '..');
const live = process.argv.includes('--live');
let failed = 0;
const ok = (msg) => console.log(`  OK    ${msg}`);
const warn = (msg, fix) => console.log(`  WARN  ${msg}${fix ? `\n        -> ${fix}` : ''}`);
const fail = (msg, fix) => { failed++; console.log(`  FAIL  ${msg}${fix ? `\n        -> ${fix}` : ''}`); };

async function getJson(url, init = {}) {
  const res = await fetch(url, { ...init, signal: AbortSignal.timeout(init.timeoutMs ?? 5000) });
  let body = null;
  try { body = await res.json(); } catch { /* not JSON */ }
  return { status: res.status, body };
}

console.log('AgentAudit preflight\n');

// 1. Node
const [maj, min] = process.versions.node.split('.').map(Number);
if (maj > 22 || (maj === 22 && min >= 9)) ok(`Node ${process.versions.node}`);
else fail(`Node ${process.versions.node} is too old`, 'Install Node 22.9+ (current LTS) from nodejs.org');

// 2. .env
const baseUrl = process.env.OPENAI_BASE_URL;
const apiKey = process.env.OPENAI_API_KEY || 'local-dev';
const model = process.env.AGENTAUDIT_MODEL || 'claude';
if (!existsSync(path.join(root, '.env'))) fail('.env not found', 'Copy-Item .env.example .env');
else if (!baseUrl) fail('OPENAI_BASE_URL is not set in .env', 'Set OPENAI_BASE_URL=http://127.0.0.1:8787/v1');
else ok(`.env loaded (gateway ${baseUrl}, model ${model})`);

// 3. SubAPI gateway
if (baseUrl) {
  const origin = new URL(baseUrl).origin;
  const headers = { Authorization: `Bearer ${apiKey}` };
  try {
    const health = await getJson(`${origin}/health`, { headers });
    if (health.status === 401) {
      fail('SubAPI rejected the key (401)', 'Set OPENAI_API_KEY in .env to the SUBAPI_API_KEY value from subAPI/.env');
    } else if (health.status !== 200) {
      fail(`SubAPI /health returned ${health.status}`);
    } else {
      // SubAPI shape: { paused_providers: { claude: { paused_until, reason, known_reset } } }
      const paused = health.body?.paused_providers ?? {};
      const provider = model.startsWith('codex') ? 'codex' : 'claude';
      const p = paused[provider];
      if (p) fail(`SubAPI has paused ${provider} (usage limit) until ${p.paused_until ?? 'unknown'}`,
        'Wait until then, or POST /admin/resume if you switched accounts');
      else ok(`SubAPI is up at ${origin} (active ${health.body?.active_requests ?? 0}, queued ${health.body?.queued_requests ?? 0})`);

      const models = await getJson(`${baseUrl.replace(/\/$/, '')}/models`, { headers });
      const ids = (models.body?.data ?? []).map((m) => m.id);
      const routeName = model.includes('/') ? model.split('/')[0] : model;
      if (ids.includes(routeName) || ids.includes(model)) ok(`model "${model}" is routable`);
      else fail(`model "${model}" is not in /v1/models (${ids.join(', ')})`, 'Use claude, claude/haiku, claude/sonnet, claude/opus or codex');

      if (live) {
        const t0 = Date.now();
        const chat = await getJson(`${baseUrl.replace(/\/$/, '')}/chat/completions`, {
          method: 'POST',
          headers: { ...headers, 'Content-Type': 'application/json' },
          body: JSON.stringify({ model, messages: [{ role: 'user', content: 'Reply with the single word: ready' }] }),
          timeoutMs: 150000,
        });
        if (chat.status === 200) ok(`live request OK in ${Date.now() - t0} ms, ${chat.body?.usage?.total_tokens ?? '?'} tokens: "${chat.body?.choices?.[0]?.message?.content?.trim()}"`);
        else fail(`live request failed: ${chat.status} ${chat.body?.error?.code ?? ''} ${chat.body?.error?.message ?? ''}`, 'Run npm run doctor in the subAPI folder');
      }
    }
  } catch (err) {
    fail(`SubAPI is not reachable at ${origin} (${err.cause?.code ?? err.name})`,
      'Start it in another terminal: cd D:\\Riseup\\subAPI; npm start');
  }
}

// 4. Target and golden cases
let cases;
try {
  cases = JSON.parse(readFileSync(path.join(root, 'evals', 'golden', 'cases.json'), 'utf8'));
  ok(`evals/golden/cases.json parsed (${cases.cases.length} cases)`);
} catch (err) {
  fail(`evals/golden/cases.json is invalid: ${err.message}`);
}
if (cases) {
  const t = cases.target;
  const dir = path.join(root, t.path);
  if (!existsSync(path.join(dir, '.git'))) {
    fail(`target ${t.name} not found in ${t.path}`, 'npm run setup:targets');
  } else {
    let head = '';
    try { head = execFileSync('git', ['rev-parse', 'HEAD'], { cwd: dir }).toString().trim(); } catch { /* ignore */ }
    if (head === t.commit) ok(`target ${t.name} at pinned ${t.commit.slice(0, 7)}`);
    else fail(`target ${t.name} is at ${head.slice(0, 7) || 'unknown'}, expected ${t.commit.slice(0, 7)}`, 'npm run setup:targets');

  }

  // Every expected symbol must exist in its case's target, or the case can never pass.
  // A case may set its own target (e.g. the demo server); otherwise it uses the default one.
  let missing = 0;
  for (const c of cases.cases) {
    const tdir = path.join(root, (c.target ?? t).path);
    if (!existsSync(tdir)) { missing++; fail(`${c.id}: target ${(c.target ?? t).path} not found`); continue; }
    for (const e of c.expected) {
      const file = path.join(tdir, e.file);
      if (!existsSync(file) || !readFileSync(file, 'utf8').includes(e.symbol)) {
        missing++;
        fail(`${c.id}: symbol "${e.symbol}" not found in ${(c.target ?? t).path}/${e.file}`);
      }
    }
    for (const m of c.must_not ?? []) {
      const file = path.join(tdir, m.file);
      if (!existsSync(file) || !m.symbols.some((sym) => readFileSync(file, 'utf8').includes(sym))) {
        missing++;
        fail(`${c.id}: false-positive trap "${m.symbols[0]}" not found in ${(c.target ?? t).path}/${m.file}`);
      }
    }
  }
  if (!missing) ok(`every expected symbol exists in its target (${cases.cases.length} cases)`);
}

console.log(failed ? `\n${failed} check(s) failed.` : '\nAll checks passed.');
process.exit(failed ? 1 : 0);
