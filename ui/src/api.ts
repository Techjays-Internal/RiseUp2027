import type { RunDone, TraceEvent } from "./types";

export async function getJSON<T>(url: string): Promise<T> {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`${r.status}: ${await r.text()}`);
  return r.json() as Promise<T>;
}

export async function startRun(body: { case: string; engine: string; model: string | null }): Promise<string> {
  const r = await fetch("/api/runs", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  if (!r.ok) {
    const detail = await r.json().catch(() => ({ detail: r.statusText }));
    throw new Error(detail.detail ?? r.statusText);
  }
  return ((await r.json()) as { run_id: string }).run_id;
}

/** Live trace over Server-Sent Events. Returns a function that stops listening. */
export function streamRun(runId: string, onEvent: (e: TraceEvent) => void, onDone: (d: RunDone) => void, onError: (msg: string) => void): () => void {
  const es = new EventSource(`/api/runs/${runId}/events`);
  let finished = false;
  es.onmessage = (m) => onEvent(JSON.parse(m.data) as TraceEvent);
  es.addEventListener("done", (m) => {
    finished = true;
    es.close();
    onDone(JSON.parse((m as MessageEvent).data) as RunDone);
  });
  es.onerror = () => {
    if (!finished) onError("Lost the connection to the local server. Is `uv run itc serve` still running?");
    es.close();
  };
  return () => es.close();
}
