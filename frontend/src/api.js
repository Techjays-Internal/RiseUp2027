// Calls to the Django JSON API (weather/views.py). Every function throws an Error whose
// message is the server's own `error` text, so the page can show it as it is.

async function request(path, options = {}) {
  let response;
  try {
    response = await fetch(path, options);
  } catch {
    throw new Error("The server is not running. Start it with: python manage.py runserver");
  }
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(body.error || `The server answered ${response.status}.`);
  }
  return body;
}

// Asks for a streamed answer: the server sends one JSON line per step as it happens
// (passed to onStep), then a "done" line with the status and body of the saved run.
// A plain JSON reply (a refused request, or an older server) is handled as before.
export async function ask({ question, asOf, engine, model }, onStep = () => {}) {
  let response;
  try {
    response = await fetch("/api/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question, as_of: asOf, engine, model, stream: true }),
    });
  } catch {
    throw new Error("The server is not running. Start it with: python manage.py runserver");
  }
  const type = response.headers.get("Content-Type") || "";
  if (!type.includes("application/x-ndjson") || !response.body) {
    const body = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(body.error || `The server answered ${response.status}.`);
    return body;
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let end;
    while ((end = buffer.indexOf("\n")) >= 0) {
      const line = buffer.slice(0, end).trim();
      buffer = buffer.slice(end + 1);
      if (!line) continue;
      const message = JSON.parse(line);
      if (message.type === "step") onStep(message);
      if (message.type === "done") {
        if (message.status !== 200) {
          throw new Error(message.body.error || `The server answered ${message.status}.`);
        }
        return message.body;
      }
    }
  }
  throw new Error("The server stopped before the answer was ready. See the server log.");
}

export const getRun = (id) => request(`/api/runs/${id}`);
// One page of saved runs, newest first; `before` (a run id) asks for the page after it.
export const listRuns = (before) =>
  request(`/api/runs?limit=20${before ? `&before=${before}` : ""}`).then((body) => ({
    runs: body.runs,
    more: Boolean(body.more),
  }));
export const getStatus = () => request("/api/status");
export const getLegend = () => request("/api/legend");

// Model usage (weather/usage_views.py): totals per period, newest first; a page of calls
// between two dates (both inclusive) without their text; one call with all its text.
// Empty values are left out of the query string.
const query = (params) => new URLSearchParams(Object.entries(params).filter(([, v]) => v)).toString();
export const getUsageSummary = (period, source) => request(`/api/usage/summary?${query({ period, source })}`);
export const listUsageCalls = (range) => request(`/api/usage/calls?${query(range)}`);
export const getUsageCall = (id) => request(`/api/usage/calls/${id}`);
