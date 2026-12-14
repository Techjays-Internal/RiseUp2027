// Local web UI for the staffing agent (demo tool, single user, localhost only).
// npm run ui  →  http://localhost:3000
import { createServer } from 'node:http';
import { readFileSync, rmSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { randomUUID } from 'node:crypto';
import { runAgent } from './agent-sdk.mjs';
import { loadBookings, BOOKINGS_FILE } from './bookings.mjs';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const PORT = Number(process.env.PORT || 3000);
const HOST = '127.0.0.1'; // never exposed beyond this machine

// Approvals waiting for a click: id -> resolve(true | false)
const pendingApprovals = new Map();
// Questions from the agent (ask_manager) waiting for an answer: id -> resolve(text | null)
const pendingQuestions = new Map();
let running = false;

function json(res, status, body) {
  res.writeHead(status, { 'Content-Type': 'application/json' });
  res.end(JSON.stringify(body));
}

async function readBody(req) {
  let data = '';
  for await (const chunk of req) {
    data += chunk;
    if (data.length > 10_000) throw new Error('body too large');
  }
  return data ? JSON.parse(data) : {};
}

// One run, streamed to the browser as Server-Sent Events.
async function ask(req, res, question) {
  if (running) return json(res, 409, { error: 'The agent is already working on a question. Wait for it to finish.' });
  running = true;
  res.writeHead(200, { 'Content-Type': 'text/event-stream', 'Cache-Control': 'no-cache', Connection: 'keep-alive' });
  const send = (event) => res.write(`data: ${JSON.stringify(event)}\n\n`);
  let closed = false;
  req.on('close', () => {
    closed = true;
    // Browser went away: refuse anything still waiting for a click.
    for (const [id, resolve] of pendingApprovals) {
      resolve(false);
      pendingApprovals.delete(id);
    }
    for (const [id, resolve] of pendingQuestions) {
      resolve(null);
      pendingQuestions.delete(id);
    }
  });

  send({ type: 'start', question });
  try {
    await runAgent(question, {
      log: (line) => console.log(line),
      onEvent: (e) => !closed && send(e),
      // The guardrail asks the browser and waits for Approve / Reject.
      approve: (summary, args) =>
        new Promise((resolve) => {
          if (closed) return resolve(null);
          const id = randomUUID();
          pendingApprovals.set(id, resolve);
          send({ type: 'approval_needed', id, summary, args });
        }),
      // ask_manager: show the question in the browser and wait for the answer.
      askManager: (question, options) =>
        new Promise((resolve) => {
          if (closed) return resolve(null);
          const id = randomUUID();
          pendingQuestions.set(id, resolve);
          send({ type: 'question_needed', id, question, options });
        }),
    });
  } catch (e) {
    if (!closed) send({ type: 'error', message: e.message });
  } finally {
    running = false;
    if (!closed) {
      send({ type: 'end' });
      res.end();
    }
  }
}

const server = createServer(async (req, res) => {
  const url = new URL(req.url, `http://${req.headers.host}`);
  try {
    if (req.method === 'GET' && url.pathname === '/') {
      res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' });
      return res.end(readFileSync(join(root, 'ui', 'index.html')));
    }
    if (req.method === 'GET' && url.pathname === '/api/ask') {
      const q = (url.searchParams.get('q') || '').trim();
      if (!q || q.length > 500) return json(res, 400, { error: 'Ask a question (up to 500 characters).' });
      return ask(req, res, q);
    }
    if (req.method === 'POST' && url.pathname === '/api/approve') {
      const { id, approved } = await readBody(req);
      const resolve = pendingApprovals.get(id);
      if (!resolve) return json(res, 404, { error: 'No booking is waiting for approval.' });
      pendingApprovals.delete(id);
      resolve(approved === true);
      return json(res, 200, { ok: true });
    }
    if (req.method === 'POST' && url.pathname === '/api/answer') {
      const { id, answer } = await readBody(req);
      const resolve = pendingQuestions.get(id);
      if (!resolve) return json(res, 404, { error: 'No question is waiting for an answer.' });
      const text = String(answer ?? '').trim().slice(0, 300);
      if (!text) return json(res, 400, { error: 'Type an answer or pick an option.' });
      pendingQuestions.delete(id);
      resolve(text);
      return json(res, 200, { ok: true });
    }
    if (req.method === 'GET' && url.pathname === '/api/info') {
      return json(res, 200, {
        model: process.env.CLAUDE_MODEL || 'claude-sonnet-5-5',
        today: process.env.TODAY || new Date().toISOString().slice(0, 10),
      });
    }
    if (req.method === 'GET' && url.pathname === '/api/bookings') {
      return json(res, 200, { bookings: loadBookings() });
    }
    if (req.method === 'POST' && url.pathname === '/api/reset') {
      if (running) return json(res, 409, { error: 'Wait for the agent to finish first.' });
      rmSync(BOOKINGS_FILE, { force: true }); // only the demo's saved bookings file
      return json(res, 200, { bookings: [] });
    }
    json(res, 404, { error: 'Not found' });
  } catch (e) {
    json(res, 500, { error: e.message });
  }
});

server.listen(PORT, HOST, () => console.log(`Staffing agent UI: http://localhost:${PORT}`));
