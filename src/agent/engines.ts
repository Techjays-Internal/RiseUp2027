// Two implementations of the same agent:
//   aisdk — the product engine, on the Vercel AI SDK (DECISIONS D8)
//   raw   — the Week 1 hand-written loop, kept as the baseline the framework is compared against
//   single — Week 3 baseline: no agent loop, the code pasted into one prompt and one report_findings call
// Mastra was spiked and rejected; its results are recorded in DECISIONS D8.
import type { Config } from '../config.ts';
import type { Report } from '../findings.ts';
import type { ScanOptions } from './rawLoop.ts';

export const ENGINES = ['aisdk', 'raw', 'single'] as const;
export type Engine = (typeof ENGINES)[number];

export function parseEngine(v: string | undefined): Engine {
  const e = (v ?? process.env.AGENTAUDIT_ENGINE ?? 'aisdk') as Engine;
  if (!ENGINES.includes(e)) throw new Error(`unknown engine "${v ?? e}". Use one of: ${ENGINES.join(', ')}`);
  return e;
}

export async function runScan(engine: Engine, cfg: Config, opts: ScanOptions): Promise<Report> {
  if (engine === 'single') return (await import('./singleShot.ts')).scanSingle(cfg, opts);
  if (engine === 'raw') return (await import('./rawLoop.ts')).scanRaw(cfg, opts);
  return (await import('./aisdkAgent.ts')).scanAiSdk(cfg, opts);
}
