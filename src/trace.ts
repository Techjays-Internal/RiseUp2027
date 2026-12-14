// Step-by-step JSONL trace: one line per event, flushed as it happens so a crashed run still has a trace.
// With live=true each event is also printed to the terminal as a one-line summary (used by `scan` and the demo).
import { appendFileSync, mkdirSync, writeFileSync } from 'node:fs';
import path from 'node:path';

export type TraceEvent =
  | { type: 'run_start'; target: string; focus?: string; model: string; max_steps: number }
  | { type: 'model_call'; step: number; ms: number; prompt_tokens: number; completion_tokens: number; request_id?: string; content?: string | null; tool_calls: { name: string; arguments: string }[] }
  | { type: 'tool_call'; step: number; name: string; arguments: string; ok: boolean; ms: number; result_chars: number; result_preview: string }
  | { type: 'error'; step: number; message: string }
  | { type: 'harness'; step: number; event: 'retry' | 'trim' | 'loop_block' | 'budget_warning' | 'final_step' | 'budget_stop'; detail: string }
  | { type: 'run_end'; stop_reason: string; findings: number; steps: number; total_tokens: number; total_ms: number };

const color = process.stdout.isTTY && !process.env.NO_COLOR;
const paint = (code: string, s: string) => (color ? `\x1b[${code}m${s}\x1b[0m` : s);
const dim = (s: string) => paint('2', s);
const green = (s: string) => paint('32', s);
const red = (s: string) => paint('31', s);
const yellow = (s: string) => paint('33', s);
const bold = (s: string) => paint('1', s);
const oneLine = (s: string, n: number) => {
  const t = s.replace(/\s+/g, ' ').trim();
  return t.length > n ? t.slice(0, n - 3) + '...' : t;
};

/** Short, readable form of tool arguments: key=value pairs, long values clipped. */
function args(name: string, json: string): string {
  try {
    const a = JSON.parse(json) as Record<string, unknown>;
    if (name === 'record_finding') return `${a.severity} ${a.category} in ${a.file}#${a.symbol}`;
    if (name === 'finish') return '';
    return Object.entries(a).map(([k, v]) => `${k}=${oneLine(typeof v === 'string' ? v : JSON.stringify(v), 60)}`).join(' ');
  } catch {
    return oneLine(json, 80);
  }
}

function render(e: TraceEvent): string | undefined {
  switch (e.type) {
    case 'run_start':
      return dim(`trace: run started · model ${e.model} · max ${e.max_steps} steps`);
    case 'model_call':
      return `${bold(`step ${String(e.step).padStart(2)}`)} ${dim(`model ${(e.ms / 1000).toFixed(1)}s · in ${e.prompt_tokens} / out ${e.completion_tokens} tok`)}`;
    case 'tool_call': {
      const blocked = !e.ok && /^blocked:/.test(e.result_preview);
      const loop = !e.ok && /^loop guard/.test(e.result_preview);
      const status = e.ok ? green('ok     ') : blocked ? red('BLOCKED') : loop ? yellow('LOOP   ') : yellow('ERROR  ');
      const head = `        ${status} ${bold(e.name)} ${args(e.name, e.arguments)}`;
      const detail = e.ok
        ? e.name === 'record_finding' || e.name === 'finish' ? '' : dim(`-> ${oneLine(e.result_preview, 90)}`)
        : (blocked ? red : yellow)(`-> ${oneLine(e.result_preview.replace(/^blocked: /, ''), 110)}`);
      return detail ? `${head}\n                ${detail}` : head;
    }
    case 'error':
      return red(`        error: ${oneLine(e.message, 140)}`);
    case 'harness':
      return yellow(`        harness ${e.event}: ${oneLine(e.detail, 120)}`);
    case 'run_end':
      return dim(`trace: run ended (${e.stop_reason}) · ${e.findings} finding(s) · ${e.steps} steps · ${e.total_tokens} tokens · ${(e.total_ms / 1000).toFixed(1)} s`);
  }
}

export class Trace {
  readonly file: string;
  constructor(dir: string, private readonly live = false) {
    mkdirSync(dir, { recursive: true });
    this.file = path.join(dir, 'trace.jsonl');
    writeFileSync(this.file, '');
  }
  log(e: TraceEvent) {
    appendFileSync(this.file, JSON.stringify({ ts: new Date().toISOString(), ...e }) + '\n');
    if (this.live) {
      const line = render(e);
      if (line) console.log(line);
    }
  }
}
