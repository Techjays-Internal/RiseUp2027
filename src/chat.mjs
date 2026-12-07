// Talk to one of the agents yourself in the terminal.
//   npm run chat                      -> counter (you are the technician noting the customer's concern)
//   npm run chat -- diagnosis JOB-1   -> diagnosis (you are the technician reviewing the AI's assessment)
//   npm run chat -- estimate JOB-1    -> one-shot draft estimate
//   npm run chat -- --say "Engine light is on. Phone +91 90000 00128"   -> one message, one reply, then exit
// Input can also be piped in, one message per line; the chat ends when the input ends.
import { createInterface } from 'node:readline/promises';
import { startSession, unfinished } from './agents.mjs';
import { runTurn, newTrace, saveTrace, totals, closeMcp, LOOP } from './loop.mjs';
import { recordTechnicianReview, readJobs } from './tools.mjs';

const args = process.argv.slice(2);
const sayAt = args.indexOf('--say');
const said = sayAt >= 0 ? args.splice(sayAt, 2)[1] : null;
if (sayAt >= 0 && !said) { console.error('Usage: npm run chat -- --say "what the customer said"'); process.exit(2); }
const [name = 'counter', jobId] = args;
const session = startSession(name);
if (jobId) session.jobId = jobId;
const trace = newTrace(`chat-${name}`);

async function turn(text) {
  const before = trace.steps.length;
  const { reply } = await runTurn(session, text, trace);
  for (const s of trace.steps.slice(before)) if (s.type === 'tool') console.log(`    · ${s.name} ${JSON.stringify(s.arguments).slice(0, 110)}`);
  console.log(`\nagent> ${reply}\n`);
}

if (name === 'estimate') {
  if (!jobId) { console.error('Usage: npm run chat -- estimate JOB-1'); process.exit(2); }
  await turn(`Build the estimate for ${jobId}.`);
  const missing = unfinished('estimate', readJobs().find(j => j.id === jobId));
  if (missing) { console.log(`runner> ${missing}`); await turn(missing); }
} else {
  const typing = !said && process.stdin.isTTY;
  if (typing) console.log(`You are the ${session.agent.talksTo}. Type "exit" to finish.\n`);
  if (name === 'diagnosis' && jobId) {
    await turn(`Start diagnosis for ${jobId}.`);
    const missing = unfinished('diagnosis', readJobs().find(j => j.id === jobId));
    if (missing) { console.log(`runner> ${missing}`); await turn(missing); }
  }
  // Messages come from --say, from piped input (one per line) or from the keyboard. All three end cleanly.
  const rl = said ? null : createInterface({ input: process.stdin, output: typing ? process.stdout : undefined });
  const prompt = () => { if (typing) { rl.setPrompt(`${session.agent.talksTo}> `); rl.prompt(); } };
  prompt();
  for await (const line of said ? [said] : rl) {
    const text = line.trim();
    if (text === 'exit' || (typing && !text)) break;
    if (!text) continue;
    if (!typing) console.log(`${session.agent.talksTo}> ${text}`);
    if (name === 'diagnosis' && jobId && LOOP === 'raw') recordTechnicianReview(jobId, text); // counts as the review only once an assessment exists
    await turn(text);
    prompt();
  }
  rl?.close();
}

const t = totals(trace);
console.log(`${t.model_calls} model calls, ${t.tool_calls} tool calls, ${t.prompt_tokens} in / ${t.completion_tokens} out tokens.`);
console.log(`Trace: ${await saveTrace(trace)}`);
await closeMcp();
