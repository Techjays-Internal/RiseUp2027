// Shared by the spikes: a fresh state folder with one booked job (rough idle, lean code on the scan).
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
process.env.AGENT_STATE_DIR = join(dirname(fileURLToPath(import.meta.url)), 'state');
const { runTool, resetState, readJobs, schemasFor } = await import('../src/tools.mjs');
const { agents } = await import('../src/agents.mjs');

export const agent = agents.diagnosis;
export const task = 'Start diagnosis for JOB-1.';
export const toolDefs = schemasFor(agent.tools).map(t => t.function);
export const callTool = (name, args) => runTool(name, args, agent.tools);
export const baseURL = (process.env.OPENAI_BASE_URL ?? 'http://127.0.0.1:8787/v1').replace(/\/$/, '');
export const apiKey = process.env.OPENAI_API_KEY ?? 'local-dev';
export const model = process.env.OPENAI_MODEL ?? 'claude';

export function freshJob() {
  resetState();
  runTool('check_in_car', { phone: '+91 90000 00128', customer_name: 'Lakshmi Menon', vehicle_model: 'Hyundai i20 1.2', complaint: 'Engine light on, rough idle, almost stalls at signals', symptom_details: 'Steady engine light for a week, hissing from the engine at times, mileage dropped, fine at speed, no petrol smell', drive_safety: 'caution', safety_advice: 'Short trips only, avoid highways' }, ['check_in_car']);
}
export function report(name, { ms, modelCalls, toolCalls, inTok, outTok, text }) {
  const job = readJobs()[0];
  const top = job.assessment?.causes?.[0]?.cause ?? '(no assessment saved)';
  console.log(`\n${name}: ${modelCalls} model calls, ${toolCalls} tool calls, ${inTok} in / ${outTok} out tokens, ${(ms / 1000).toFixed(1)} s`);
  console.log(`  assessment saved: ${Boolean(job.assessment)}; first-ranked cause: ${top}`);
  console.log(`  reply: ${String(text).replace(/\s+/g, ' ').slice(0, 220)}`);
}
