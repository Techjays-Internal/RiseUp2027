// Checks the harness without calling the model: tool faults over MCP, retries, repeated calls,
// context trimming, cost and confirmation wording. Run: npm run harness
// It breaks one tool at a time through the MCP server's test-only FAULT_TOOL setting.
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import { mkdtempSync } from 'node:fs';
import { tmpdir } from 'node:os';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
process.env.AGENT_STATE_DIR ??= join(root, 'state', 'eval');
process.env.AGENT_TRACE_DIR ??= mkdtempSync(join(tmpdir(), 'harness-'));
process.env.AGENT_TOOL_TIMEOUT_MS = '4000';
process.env.FAULT_SLOW_MS = '20000';
process.env.FAULT_MARK = join(process.env.AGENT_TRACE_DIR, 'crashed-once');

const { AIMessage, HumanMessage, ToolMessage } = await import('@langchain/core/messages');
const { callTool, closeMcp } = await import('../src/mcp-client.mjs');
const harness = await import('../src/harness.mjs');
const { _toolsNode } = await import('../src/loop.mjs');

const results = [];
const check = (name, pass, got) => { results.push(pass); console.log(`  ${pass ? 'pass' : 'FAIL'}  ${name}${pass ? '' : `  (got: ${JSON.stringify(got)?.slice(0, 300)})`}`); };
const PHONE = { phone: '+91 90000 00134' };
const READ = ['find_customer', 'add_concern_notes'];

async function withFault(fault, run) {
  await closeMcp();
  if (fault) process.env.FAULT_TOOL = fault; else delete process.env.FAULT_TOOL;
  try { return await run(); } finally { await closeMcp(); delete process.env.FAULT_TOOL; }
}

console.log('\nTools over MCP');
await withFault(null, async () => {
  const ok = await callTool('find_customer', PHONE, READ);
  check('a healthy tool answers', ok?.name === 'Vignesh Kumar' || Boolean(ok?.vehicles), ok);
  const bad = await callTool('find_customer', {}, READ);
  check('missing argument: an error the model can act on, not a stack trace', /Missing required argument\(s\): phone/.test(bad?.error ?? '') && !/\bat .*\.mjs/.test(bad.error), bad);
  const number = await callTool('find_customer', { phone: 9000000134 }, READ);
  check('wrong type (a number as phone): refused, naming the argument and the expected type', /phone must be a string, but got the integer 9000000134/.test(number?.error ?? '') && !number?.new_customer, number);
  const object = await callTool('find_customer', { phone: { number: '+91 90000 00134' } }, READ);
  check('wrong type (an object as phone): refused, not treated as an unknown customer', /phone must be a string, but got an object/.test(object?.error ?? ''), object);
  const jobId = await callTool('add_concern_notes', { job_id: 1, note: 'x' }, READ);
  check('wrong type on a write (a number as job_id): refused and nothing saved', /job_id must be a string/.test(jobId?.error ?? '') && /Nothing was run or saved/.test(jobId.error), jobId);
  const { runTool, schemaProblems } = await import('../src/tools.mjs');
  const all = ['register_customer', 'create_estimate', 'check_in_car'];
  const year = await runTool('register_customer', { phone: '+91 90000 00999', customer_name: 'Test Person', vehicle_model: 'Test Car', vehicle_year: '2019', fuel: 'petrol', vehicle_reg: 'TN00XX0000' }, all);
  check('wrong type (year as text): refused before the record is saved', /vehicle_year must be a whole number, but got the string "2019"/.test(year?.error ?? ''), year);
  const fuel = await runTool('register_customer', { phone: '+91 90000 00999', customer_name: 'Test Person', vehicle_model: 'Test Car', vehicle_year: 2019, fuel: 'kerosene', vehicle_reg: 'TN00XX0000' }, all);
  check('value outside the allowed list: refused with the allowed values', /fuel must be one of petrol, diesel, cng, hybrid, electric/.test(fuel?.error ?? ''), fuel);
  const nested = await runTool('create_estimate', { job_id: 'JOB-1', lines: [{ sku: 'DIAG-OBD', qty: '2', priority: 'urgent', reason: 'x' }] }, all);
  check('wrong types inside a list: each one is named with its position', /lines\[0\]\.qty must be a whole number/.test(nested?.error ?? '') && /lines\[0\]\.priority must be one of safety, recommended/.test(nested.error), nested);
  check('a correct call has no schema problems', schemaProblems({ type: 'object', properties: { phone: { type: 'string' } }, required: ['phone'] }, { phone: '+91 90000 00134', extra: 1 }).length === 0);
  const unknown = await callTool('create_estimate', {}, READ);
  check('a tool outside the agent\'s list is refused before it reaches the server', /Unknown tool create_estimate/.test(unknown?.error ?? ''), unknown);
  const nobody = await callTool('find_customer', { phone: '+91 11111 11111' }, READ);
  check('empty lookup: says what to do next', /new customer/i.test(JSON.stringify(nobody)), nobody);
});
await withFault('find_customer:error:1', async () => {
  const r = await callTool('find_customer', PHONE, READ);
  check('tool throws once: tried again and answered', Boolean(r?.vehicles) && r._attempts === 2, r);
});
await withFault('find_customer:crash:1', async () => {
  const started = Date.now();
  const r = await callTool('find_customer', PHONE, READ);
  check('server process killed mid-call: restarted and answered, without waiting for the timeout', Boolean(r?.vehicles) && r._attempts === 2 && Date.now() - started < 3500, { ...r, ms: Date.now() - started });
});
await withFault('find_customer:malformed', async () => {
  const r = await callTool('find_customer', PHONE, READ);
  check('tool keeps returning non-JSON: gives up after 3 tries with advice', /not JSON/.test(r?.error ?? '') && /tried 3 times/.test(r.error) && /do not guess/.test(r.error) && r._attempts === 3, r);
});
await withFault('find_customer:empty', async () => {
  const r = await callTool('find_customer', PHONE, READ);
  check('tool returns nothing at all: reported as a failure, not as "no customer"', /where a record was expected/.test(r?.error ?? ''), r);
});
await withFault('find_customer:slow:1', async () => {
  const started = Date.now();
  const r = await callTool('find_customer', PHONE, READ);
  check('tool hangs once: timed out after 4 s, tried again and answered', Boolean(r?.vehicles) && r._attempts === 2 && Date.now() - started < 15_000, { ...r, ms: Date.now() - started });
});
await withFault('add_concern_notes:error', async () => {
  const r = await callTool('add_concern_notes', { job_id: 'JOB-1', note: 'x' }, READ);
  check('a write that fails is not retried, and the model is told to check the job', r?._attempts === 1 && /not retried/.test(r.error) && /get_job/.test(r.error), r);
});

console.log('\nRepeated calls');
const call = (id, args = PHONE) => ({ id, name: 'find_customer', args, type: 'tool_call' });
const ai = c => new AIMessage({ content: '', tool_calls: [c] });
const tool = id => new ToolMessage({ content: '{}', tool_call_id: id, name: 'find_customer' });
const twice = [new HumanMessage('old turn'), ai(call('a')), tool('a'), new HumanMessage('new turn'), ai(call('b')), tool('b'), ai(call('c')), tool('c'), ai(call('d'))];
check('counts identical calls in this turn only', harness.timesAlreadyCalled(twice, call('d')) === 2, harness.timesAlreadyCalled(twice, call('d')));
check('different arguments are a different call', harness.timesAlreadyCalled(twice, call('d', { phone: 'x' })) === 0);
await withFault(null, async () => {
  const out = await _toolsNode({ messages: twice, agent: 'counter' }, { configurable: { thread_id: 'harness-check' } });
  const body = JSON.parse(out.messages[0].content);
  check('the third identical call is refused with a reason', /already called 2 times/.test(body.error ?? ''), body);
  const fine = await _toolsNode({ messages: twice.slice(0, 7), agent: 'counter' }, { configurable: { thread_id: 'harness-check' } });
  check('the second identical call still runs', Boolean(JSON.parse(fine.messages[0].content).vehicles), fine.messages[0].content);
});

console.log('\nContext');
const big = n => new ToolMessage({ content: 'x'.repeat(n), tool_call_id: `t${n}`, name: 'read_obd_scan' });
const long = [new HumanMessage('start'), ...Array.from({ length: 10 }, () => big(20_000))];
const view = harness.trimForModel(long, 120_000);
check('under budget: nothing changes', harness.trimForModel(long.slice(0, 4), 120_000).trimmed === 0);
check('over budget: oldest tool results become one-line notes', view.trimmed === 4 && /removed to save space/.test(view.messages[1].content), view.trimmed);
check('the six newest tool results are kept whole', view.messages.slice(-6).every(m => m.content.length === 20_000));
check('the saved conversation is not changed', long[1].content.length === 20_000);

console.log('\nCost and confirmation');
check('cost estimate: 1M in + 1M out at the listed prices', harness.costOf(1e6, 1e6) === harness.PRICE.input_per_mtok + harness.PRICE.output_per_mtok, harness.costOf(1e6, 1e6));
check('"yes" confirms; a correction does not', harness.saidYes('Yes.') && harness.saidYes('ok') && !harness.saidYes('yes but the year is 2020') && !harness.saidYes('no'));
check('register_customer needs confirmation; reads do not', harness.CONFIRM_TOOLS.has('register_customer') && !harness.CONFIRM_TOOLS.has('find_customer'));

const failed = results.filter(r => !r).length;
console.log(`\n${results.length - failed} of ${results.length} harness checks passed`);
process.exit(failed ? 1 : 0);
