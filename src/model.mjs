// Model endpoint settings and a plain Chat Completions call. Used by the raw loop and by the
// simulated customer and technician in the scenario runner.
export const BASE_URL = (process.env.OPENAI_BASE_URL ?? 'http://127.0.0.1:8787/v1').replace(/\/$/, '');
export const API_KEY = process.env.OPENAI_API_KEY ?? 'local-dev';
export const MODEL = process.env.OPENAI_MODEL ?? 'claude';
export const MAX_STEPS = Number(process.env.AGENT_MAX_STEPS ?? 10);
// The evals can run the agents on a weaker model. The simulated people and the judge then stay on
// these, so only the agents change.
export const SIM_MODEL = process.env.SIM_MODEL ?? MODEL;
export const JUDGE_MODEL = process.env.JUDGE_MODEL ?? SIM_MODEL;

export async function callModel(messages, tools, model = MODEL) {
  const started = Date.now();
  const body = { model, messages, ...(tools?.length ? { tools, tool_choice: 'auto' } : {}) };
  // Up to three tries. The gateway returns 502 when the CLI's tool-call JSON cannot be parsed,
  // and now and then a request stalls until the client timeout.
  let lastError;
  for (let attempt = 1; attempt <= 3; attempt++) {
    try {
      const res = await fetch(`${BASE_URL}/chat/completions`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${API_KEY}` },
        body: JSON.stringify(body),
        signal: AbortSignal.timeout(150_000),
      });
      const text = await res.text();
      if (res.ok) {
        const data = JSON.parse(text);
        return { message: data.choices[0].message, usage: data.usage ?? {}, latency_ms: Date.now() - started, attempts: attempt };
      }
      lastError = new Error(`Model call failed (${res.status}): ${text.slice(0, 400)}`);
      if (res.status !== 502 && res.status !== 429 && res.status < 500) throw lastError;
    } catch (err) {
      lastError = err;
      if (err.name !== 'TimeoutError' && err.name !== 'AbortError' && !/failed \((502|429|5\d\d)\)|fetch failed/.test(err.message)) throw err;
    }
    await new Promise(done => setTimeout(done, 2000 * attempt));
  }
  throw lastError;
}
