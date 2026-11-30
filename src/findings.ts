import { z } from 'zod';
import { CATEGORY_IDS, SEVERITIES } from './taxonomy.ts';

// One confirmed issue. The agent produces these through the record_finding tool;
// the same schema validates them (SubAPI does not validate tool arguments).
export const FindingSchema = z.object({
  file: z.string().min(1).max(500).describe('Path relative to the target root, forward slashes'),
  symbol: z.string().min(1).max(200).describe('Tool, resource, prompt, function or constant name where the issue lives'),
  start_line: z.number().int().positive().optional(),
  end_line: z.number().int().positive().optional(),
  category: z.enum(CATEGORY_IDS).describe('One AgentAudit category id'),
  cwe: z.string().regex(/^CWE-\d+$/).describe('Most specific CWE, e.g. CWE-78'),
  severity: z.enum(SEVERITIES),
  title: z.string().min(5).max(200),
  evidence: z.string().min(10).max(3000).describe('Source -> sink path with the code that proves it, quoting short snippets'),
  fix: z.string().min(10).max(2000).describe('Concrete remediation'),
  confidence: z.enum(['confirmed', 'likely']).describe('confirmed = traced end to end; likely = strong signal, part of the path unverified'),
});
export type Finding = z.infer<typeof FindingSchema>;

export interface Report {
  tool: string;
  version: string;
  target: string;
  focus?: string;
  model: string;
  started_at: string;
  finished_at: string;
  stop_reason: 'finished' | 'max_steps' | 'error';
  summary: string;
  findings: Finding[];
  usage: { steps: number; model_calls: number; prompt_tokens: number; completion_tokens: number; total_tokens: number; model_ms: number };
  error?: string;
}
