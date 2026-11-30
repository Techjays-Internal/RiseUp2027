// Unit tests for the sandbox and tools. No model calls, no allowance used.
import assert from 'node:assert/strict';
import { mkdirSync, mkdtempSync, symlinkSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { test } from 'node:test';
import type { Finding } from '../src/findings.ts';
import { runTool, toolSpecs } from '../src/tools/index.ts';
import { Sandbox } from '../src/tools/sandbox.ts';

function fixture() {
  const base = mkdtempSync(path.join(tmpdir(), 'aa-'));
  const root = path.join(base, 'target');
  mkdirSync(path.join(root, 'src'), { recursive: true });
  mkdirSync(path.join(root, 'docs'));
  writeFileSync(path.join(root, 'src', 'server.ts'), 'import { exec } from "node:child_process";\nexport function ping(host: string) {\n  exec(`ping -c 1 ${host}`);\n}\n');
  writeFileSync(path.join(root, '.env'), 'API_KEY=supersecret');
  writeFileSync(path.join(root, '.env.example'), 'API_KEY=');
  writeFileSync(path.join(root, 'docs', 'SOLUTIONS.md'), 'ping is command injection');
  writeFileSync(path.join(base, 'outside.txt'), 'outside the target');
  try { symlinkSync(path.join(base, 'outside.txt'), path.join(root, 'link.txt')); } catch { /* Windows without symlink rights */ }
  const findings: Finding[] = [];
  return { root, ctx: { sandbox: new Sandbox(root, ['docs']), findings } };
}

const call = (ctx: ReturnType<typeof fixture>['ctx'], name: string, args: unknown) => runTool(name, JSON.stringify(args), ctx);

test('read_file returns numbered lines', () => {
  const { ctx } = fixture();
  const r = call(ctx, 'read_file', { path: 'src/server.ts', start_line: 3, end_line: 3 });
  assert.ok(r.ok);
  assert.match(r.content, /^3\| +exec\(`ping -c 1 \$\{host\}`\);$/m);
});

test('sandbox blocks escapes, absolute paths, secrets, hidden paths and symlinks', () => {
  const { ctx } = fixture();
  for (const p of ['../outside.txt', 'src/../../outside.txt', '/etc/passwd', 'C:/Windows/win.ini', '.env', 'docs/SOLUTIONS.md', 'link.txt']) {
    const r = call(ctx, 'read_file', { path: p });
    assert.equal(r.ok, false, `${p} should be blocked`);
  }
  assert.ok(call(ctx, 'read_file', { path: '.env.example' }).ok, '.env.example is allowed');
});

test('blocked paths are reported as blocked even when the file does not exist', () => {
  const { ctx } = fixture();
  for (const p of ['config/.env', 'keys/server.pem', 'docs/missing.md']) {
    const r = call(ctx, 'read_file', { path: p });
    assert.equal(r.ok, false);
    assert.match(r.content, /^blocked:/, `${p} -> ${r.content}`);
  }
});

test('list_files and search_code skip blocked and hidden files', () => {
  const { ctx } = fixture();
  const list = call(ctx, 'list_files', {});
  assert.ok(list.ok);
  assert.match(list.content, /src\/server\.ts/);
  assert.doesNotMatch(list.content, /\.env \(|SOLUTIONS/);
  const hit = call(ctx, 'search_code', { query: 'exec(' });
  assert.match(hit.content, /src\/server\.ts:3:/);
  assert.match(call(ctx, 'search_code', { query: 'supersecret' }).content, /^no matches/, '.env contents are never searched');
  assert.doesNotMatch(call(ctx, 'search_code', { query: 'command injection' }).content, /SOLUTIONS/);
});

test('invalid arguments come back as an actionable error, not an exception', () => {
  const { ctx } = fixture();
  const r = runTool('read_file', '{"path": 42}', ctx);
  assert.equal(r.ok, false);
  assert.match(r.content, /invalid arguments for read_file: path/);
  assert.match(runTool('read_file', 'not json', ctx).content, /not valid JSON/);
  assert.match(runTool('rm_rf', '{}', ctx).content, /unknown tool/);
});

test('record_finding validates, dedupes and requires a real file', () => {
  const { ctx } = fixture();
  const f = {
    file: 'src/server.ts', symbol: 'ping', category: 'command-injection', cwe: 'CWE-78', severity: 'critical',
    title: 'Shell command built from host', evidence: 'host flows into exec(`ping -c 1 ${host}`)', fix: 'Use execFile with an args array', confidence: 'confirmed',
  };
  assert.ok(call(ctx, 'record_finding', f).ok);
  assert.ok(call(ctx, 'record_finding', { ...f, severity: 'high' }).ok);
  assert.equal(ctx.findings.length, 1, 'same file+symbol+category updates in place');
  assert.equal(ctx.findings[0].severity, 'high');
  assert.equal(call(ctx, 'record_finding', { ...f, category: 'not-a-category' }).ok, false);
  assert.equal(call(ctx, 'record_finding', { ...f, file: '../outside.txt' }).ok, false);
});

test('finish ends the run', () => {
  const { ctx } = fixture();
  assert.deepEqual(call(ctx, 'finish', { summary: 'done' }).finished, { summary: 'done' });
});

test('tool specs are valid JSON-schema objects without $schema', () => {
  for (const t of toolSpecs()) {
    assert.equal((t.function.parameters as any).type, 'object');
    assert.equal('$schema' in t.function.parameters, false);
  }
});
