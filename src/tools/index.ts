// The agent's four working tools plus `finish`. Every argument is validated with Zod
// before anything runs (SubAPI's emulated tool calling does not validate arguments).
import { readdirSync, readFileSync, statSync } from 'node:fs';
import path from 'node:path';
import { z } from 'zod';
import { FindingSchema, type Finding } from '../findings.ts';
import { Sandbox, SandboxError, isDenied } from './sandbox.ts';

const MAX_FILE_BYTES = 1_000_000; // skip anything bigger (bundles, data)
const MAX_READ_LINES = 300;
const MAX_TOOL_OUTPUT = 20_000; // chars returned to the model per call
const MAX_LIST = 400;

export interface ToolResult { ok: boolean; content: string; finished?: { summary: string } }
interface ToolDef<S extends z.ZodType> {
  name: string;
  description: string;
  schema: S;
  run: (args: z.infer<S>, ctx: ToolContext) => ToolResult;
}
export interface ToolContext {
  sandbox: Sandbox;
  findings: Finding[];
  /** Loop guard: how many times each exact (tool, arguments) pair has been called in this run. */
  calls?: Map<string, number>;
}

/** Identical exploration calls allowed before the loop guard refuses them (Week 2 harness). */
export const LOOP_LIMIT = 2;

const def = <S extends z.ZodType>(d: ToolDef<S>) => d;
const clip = (s: string) => (s.length > MAX_TOOL_OUTPUT ? `${s.slice(0, MAX_TOOL_OUTPUT)}\n... [truncated ${s.length - MAX_TOOL_OUTPUT} chars]` : s);
const isBinary = (buf: Buffer) => buf.subarray(0, 8000).includes(0);

function walk(sb: Sandbox, dirAbs: string, out: { rel: string; size: number }[], skipped: { n: number }) {
  for (const e of readdirSync(dirAbs, { withFileTypes: true }).sort((a, b) => a.name.localeCompare(b.name))) {
    const abs = path.join(dirAbs, e.name);
    const rel = sb.rel(abs);
    if (isDenied(rel) || sb.isHidden(rel) || e.isSymbolicLink()) { skipped.n++; continue; }
    if (e.isDirectory()) walk(sb, abs, out, skipped);
    else if (e.isFile()) out.push({ rel, size: statSync(abs).size });
    if (out.length >= MAX_LIST) return;
  }
}

const listFiles = def({
  name: 'list_files',
  description: 'List files under a directory of the target (recursive). Returns relative paths with sizes. Secrets, .git, node_modules and blocked paths are omitted.',
  schema: z.object({ dir: z.string().max(500).default('.').describe('Directory relative to the target root; "." for the root') }),
  run: ({ dir }, { sandbox }) => {
    const abs = sandbox.resolve(dir);
    if (!statSync(abs).isDirectory()) return { ok: false, content: `${dir} is not a directory` };
    const files: { rel: string; size: number }[] = [];
    const skipped = { n: 0 };
    walk(sandbox, abs, files, skipped);
    const lines = files.map((f) => `${f.rel}  (${f.size} B)`);
    if (files.length >= MAX_LIST) lines.push(`... stopped at ${MAX_LIST} files; list a subdirectory`);
    if (skipped.n) lines.push(`(${skipped.n} blocked/ignored entries not shown)`);
    return { ok: true, content: lines.join('\n') || '(empty)' };
  },
});

const readFile = def({
  name: 'read_file',
  description: `Read a text file of the target with line numbers. At most ${MAX_READ_LINES} lines per call; use start_line/end_line to page through long files.`,
  schema: z.object({
    path: z.string().min(1).max(500).describe('File path relative to the target root'),
    start_line: z.number().int().positive().optional().describe('First line (1-based). Default 1'),
    end_line: z.number().int().positive().optional().describe(`Last line, inclusive. Default start_line + ${MAX_READ_LINES - 1}`),
  }),
  run: ({ path: p, start_line, end_line }, { sandbox }) => {
    const abs = sandbox.resolve(p);
    const st = statSync(abs);
    if (!st.isFile()) return { ok: false, content: `${p} is not a file` };
    if (st.size > MAX_FILE_BYTES) return { ok: false, content: `${p} is ${st.size} bytes; files over ${MAX_FILE_BYTES} bytes are skipped` };
    const buf = readFileSync(abs);
    if (isBinary(buf)) return { ok: false, content: `${p} looks binary; skipped` };
    const all = buf.toString('utf8').split(/\r?\n/);
    const start = Math.min(start_line ?? 1, all.length);
    const end = Math.min(end_line ?? start + MAX_READ_LINES - 1, start + MAX_READ_LINES - 1, all.length);
    if (end < start) return { ok: false, content: 'end_line must be >= start_line' };
    const width = String(end).length;
    const body = all.slice(start - 1, end).map((l, i) => `${String(start + i).padStart(width)}| ${l}`).join('\n');
    const more = end < all.length ? `\n[lines ${start}-${end} of ${all.length}; call again with start_line=${end + 1} for more]` : `\n[end of file, ${all.length} lines]`;
    return { ok: true, content: clip(`${sandbox.rel(abs)}\n${body}${more}`) };
  },
});

const searchCode = def({
  name: 'search_code',
  description: 'Search file contents under the target. Literal text by default; set regex=true for a JavaScript regular expression. Returns file:line: text for each match.',
  schema: z.object({
    query: z.string().min(1).max(200),
    regex: z.boolean().default(false),
    case_sensitive: z.boolean().default(false),
    dir: z.string().max(500).default('.').describe('Limit the search to this directory'),
    max_results: z.number().int().min(1).max(100).default(50),
  }),
  run: ({ query, regex, case_sensitive, dir, max_results }, { sandbox }) => {
    let re: RegExp;
    try {
      re = new RegExp(regex ? query : query.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), case_sensitive ? '' : 'i');
    } catch (e) {
      return { ok: false, content: `invalid regex: ${(e as Error).message}` };
    }
    const abs = sandbox.resolve(dir);
    const files: { rel: string; size: number }[] = [];
    if (statSync(abs).isDirectory()) walk(sandbox, abs, files, { n: 0 });
    else files.push({ rel: sandbox.rel(abs), size: statSync(abs).size });
    const hits: string[] = [];
    for (const f of files) {
      if (f.size > MAX_FILE_BYTES) continue;
      const buf = readFileSync(path.join(sandbox.root, f.rel));
      if (isBinary(buf)) continue;
      const lines = buf.toString('utf8').split(/\r?\n/);
      for (let i = 0; i < lines.length && hits.length < max_results; i++) {
        const line = lines[i].length > 2000 ? lines[i].slice(0, 2000) : lines[i];
        if (re.test(line)) hits.push(`${f.rel}:${i + 1}: ${line.trim().slice(0, 300)}`);
      }
      if (hits.length >= max_results) break;
    }
    if (!hits.length) return { ok: true, content: `no matches for ${regex ? '/' + query + '/' : JSON.stringify(query)} in ${files.length} files` };
    return { ok: true, content: clip(hits.join('\n') + (hits.length >= max_results ? `\n[stopped at ${max_results} results; narrow the query or dir]` : '')) };
  },
});

const recordFinding = def({
  name: 'record_finding',
  description: 'Record ONE security issue you have verified in the code. Call once per distinct issue (same symbol + category = same issue). Only record issues backed by code you have read.',
  schema: FindingSchema,
  run: (finding, { sandbox, findings }) => {
    sandbox.resolve(finding.file); // must be a real, allowed file inside the target
    const f = { ...finding, file: finding.file.replaceAll('\\', '/').replace(/^\.\//, '') };
    const dup = findings.findIndex((x) => x.file === f.file && x.symbol === f.symbol && x.category === f.category);
    if (dup >= 0) {
      findings[dup] = f;
      return { ok: true, content: `updated existing finding #${dup + 1} (${f.category} in ${f.symbol})` };
    }
    findings.push(f);
    return { ok: true, content: `recorded finding #${findings.length}: ${f.severity} ${f.category} in ${f.file} ${f.symbol}` };
  },
});

const finish = def({
  name: 'finish',
  description: 'End the review. Call exactly once, after recording every confirmed issue (or none).',
  schema: z.object({ summary: z.string().min(1).max(2000).describe('2-5 sentences: what you reviewed, what you found, what you could not verify') }),
  run: ({ summary }, { findings }) => ({ ok: true, content: `review finished with ${findings.length} finding(s)`, finished: { summary } }),
});

export const TOOLS = [listFiles, readFile, searchCode, recordFinding, finish] as const;

/** OpenAI Chat Completions `tools` array. */
export function toolSpecs() {
  return TOOLS.map((t) => {
    const { $schema, ...parameters } = z.toJSONSchema(t.schema as z.ZodType, { io: 'input' }) as Record<string, unknown>;
    return { type: 'function' as const, function: { name: t.name, description: t.description, parameters } };
  });
}

/** Validate and run one tool call. Never throws: errors go back to the model as text it can act on. */
export function runTool(name: string, rawArgs: string, ctx: ToolContext): ToolResult {
  const tool = TOOLS.find((t) => t.name === name);
  if (!tool) return { ok: false, content: `unknown tool "${name}". Available: ${TOOLS.map((t) => t.name).join(', ')}` };
  let parsedJson: unknown;
  try {
    parsedJson = JSON.parse(rawArgs || '{}');
  } catch {
    return { ok: false, content: 'arguments were not valid JSON; send a JSON object matching the tool schema' };
  }
  const parsed = (tool.schema as z.ZodType).safeParse(parsedJson);
  if (!parsed.success) {
    const issues = parsed.error.issues.map((i) => `${i.path.join('.') || '(root)'}: ${i.message}`).join('; ');
    return { ok: false, content: `invalid arguments for ${name}: ${issues}` };
  }
  if (ctx.calls && name !== 'record_finding' && name !== 'finish') {
    const key = `${name}:${JSON.stringify(parsed.data)}`;
    const n = (ctx.calls.get(key) ?? 0) + 1;
    ctx.calls.set(key, n);
    if (n > LOOP_LIMIT) {
      return { ok: false, content: `loop guard: ${name} was already called ${n - 1} times with these exact arguments. Use the earlier result, try a different query or range, or record what you have and finish.` };
    }
  }
  try {
    return (tool.run as (a: unknown, c: ToolContext) => ToolResult)(parsed.data, ctx);
  } catch (e) {
    if (e instanceof SandboxError) return { ok: false, content: `blocked: ${e.message}` };
    return { ok: false, content: `${name} failed: ${(e as Error).message}` };
  }
}
