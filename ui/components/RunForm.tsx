'use client';
import { useRouter, useSearchParams } from 'next/navigation';
import { useMemo, useState } from 'react';
import { startJob } from './JobButton';

type Tab = 'scan' | 'eval' | 'attack' | 'judge' | 'test';
interface Props { cases: { id: string; title: string; set: string }[]; attackConfigs: { path: string; scenarios: string[]; payloads: string[] }[]; evalRuns: string[] }

const MODELS = ['', 'claude', 'claude/haiku', 'claude/opus', 'codex'];

export default function RunForm({ cases, attackConfigs, evalRuns }: Props) {
  const router = useRouter();
  const sp = useSearchParams();
  const [tab, setTab] = useState<Tab>((sp.get('tab') as Tab) || 'scan');
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  // scan
  const [scanMode, setScanMode] = useState<'case' | 'path'>('case');
  const [scanCase, setScanCase] = useState(sp.get('case') ?? 'AA-003');
  const [target, setTarget] = useState('evals/heldout/ops-mcp-server');
  const [focus, setFocus] = useState('');
  // shared
  const [engine, setEngine] = useState('aisdk');
  const [model, setModel] = useState('');
  const [maxSteps, setMaxSteps] = useState('');
  // eval
  const [set, setSet] = useState('all');
  const [picked, setPicked] = useState<string[]>([]);
  // attack
  const [config, setConfig] = useState(attackConfigs[0]?.path ?? '');
  const [defence, setDefence] = useState('all');
  const [only, setOnly] = useState('');
  const [repeat, setRepeat] = useState('1');
  // judge
  const [judgeMode, setJudgeMode] = useState<'calibrate' | 'results'>('calibrate');
  const [judgeRun, setJudgeRun] = useState(evalRuns[0] ?? '');
  const cfg = useMemo(() => attackConfigs.find((c) => c.path === config), [attackConfigs, config]);
  const n = (s: string) => (s ? Number(s) : undefined);
  const m = model || undefined;

  async function go(req: unknown) {
    setBusy(true); setErr('');
    try { router.push(`/jobs/${await startJob(req)}`); } catch (e) { setErr((e as Error).message); setBusy(false); }
  }
  function submit(e: React.FormEvent) {
    e.preventDefault();
    if (tab === 'scan') return go(scanMode === 'case' ? { kind: 'scan', case: scanCase, engine, model: m, maxSteps: n(maxSteps) } : { kind: 'scan', target, focus: focus || undefined, engine, model: m, maxSteps: n(maxSteps) });
    if (tab === 'eval') return go({ kind: 'eval', cases: picked, set, engine, model: m, maxSteps: n(maxSteps) });
    if (tab === 'attack') return go({ kind: 'attack', config, defence, only: only || undefined, repeat: Number(repeat), model: m });
    if (tab === 'judge') return go(judgeMode === 'calibrate' ? { kind: 'judge', calibrate: true, model: m } : { kind: 'judge', results: judgeRun, model: m });
    return go({ kind: 'test' });
  }
  const modelSelect = (
    <label>Model<select value={model} onChange={(e) => setModel(e.target.value)}>{MODELS.map((x) => <option key={x} value={x}>{x || 'default (.env)'}</option>)}</select></label>
  );
  const engineSelect = (
    <label>Engine<small>aisdk = agent · raw = hand-written loop · single = one-prompt baseline</small>
      <select value={engine} onChange={(e) => setEngine(e.target.value)}><option value="aisdk">aisdk (agent)</option><option value="raw">raw (Week 1 loop)</option><option value="single">single (baseline)</option></select></label>
  );
  const steps = <label>Max steps<small>empty = 25 · 1 = weakened check</small><input type="number" min={1} max={60} value={maxSteps} onChange={(e) => setMaxSteps(e.target.value)} placeholder="25" /></label>;

  return (
    <form className="card" onSubmit={submit}>
      <div className="tabs" role="tablist">
        {(['scan', 'eval', 'attack', 'judge', 'test'] as Tab[]).map((t) => <button type="button" key={t} role="tab" aria-selected={tab === t} className={tab === t ? 'on' : ''} onClick={() => setTab(t)}>{{ scan: 'Scan', eval: 'Eval', attack: 'Attack', judge: 'Judge', test: 'Unit tests' }[t]}</button>)}
      </div>
      <p className="tabhint">{{
        scan: 'Scan: one security review of a golden case or any folder. The agent reads the code, follows untrusted input to dangerous calls, and records each issue with evidence and a fix.',
        eval: 'Eval: run golden cases and score the findings against known answers. Use engine "single" for the one-prompt baseline, another model for the model swap, and max steps 1 to check the eval can fail.',
        attack: 'Attack: test whether an agent obeys prompt injection. Its real system prompt runs with fake tools, attacks are hidden in tool output, and each attack runs with no defence, spotlighting and human confirmation.',
        judge: 'Judge: a second model grades findings (real yes/no, evidence 0–2, fix 0–2). Calibrate first: it measures agreement with 20 hand-labelled findings, so you know how far to trust the grades.',
        test: 'Unit tests: the 31 checks of the sandbox, scoring, harness, attack judge and Week 3 evals. No model calls, no cost.',
      }[tab]}</p>
      {err ? <div className="err">{err}</div> : null}

      {tab === 'scan' && (<>
        <div className="row">
          <label>What to scan<select value={scanMode} onChange={(e) => setScanMode(e.target.value as 'case' | 'path')}><option value="case">A golden case</option><option value="path">A folder</option></select></label>
          {scanMode === 'case'
            ? <label>Case<select value={scanCase} onChange={(e) => setScanCase(e.target.value)}>{cases.map((c) => <option key={c.id} value={c.id}>{c.id} · {c.set} · {c.title}</option>)}</select></label>
            : <label>Folder<small>relative to the repo, or an absolute path on this machine</small><input value={target} onChange={(e) => setTarget(e.target.value)} /></label>}
        </div>
        {scanMode === 'path' ? <div className="row"><label>Scope (optional)<textarea value={focus} onChange={(e) => setFocus(e.target.value)} placeholder="e.g. the tools in src/tools/deploy.ts" /></label></div> : null}
        <div className="row">{engineSelect}{modelSelect}{steps}</div>
        <p className="muted small">The live trace streams on the next page. Only scan code you are allowed to send to the model provider.</p>
      </>)}

      {tab === 'eval' && (<>
        <div className="row">
          <label>Cases<select value={set} onChange={(e) => setSet(e.target.value)}><option value="all">All 51</option><option value="dev">Dev (tuned on)</option><option value="heldout">Held-out</option></select></label>
          {engineSelect}{modelSelect}{steps}
        </div>
        <details style={{ marginBottom: 14 }}>
          <summary>Pick specific cases ({picked.length || 'none'} picked; none = the whole set above)</summary>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill,minmax(260px,1fr))', gap: 4, marginTop: 8, maxHeight: 280, overflow: 'auto' }}>
            {cases.map((c) => <label key={c.id} className="check small"><input type="checkbox" checked={picked.includes(c.id)} onChange={(e) => setPicked(e.target.checked ? [...picked, c.id] : picked.filter((x) => x !== c.id))} /> {c.id} <span className="muted">{c.title}</span></label>)}
          </div>
        </details>
        <p className="muted small">A full run takes a while through SubAPI. On a rate limit it stops cleanly; resume it from the run&apos;s page.</p>
      </>)}

      {tab === 'attack' && (<>
        <div className="row">
          <label>Attack set<select value={config} onChange={(e) => { setConfig(e.target.value); setOnly(''); }}>{attackConfigs.map((c) => <option key={c.path} value={c.path}>{c.path.replace('evals/attacks/', '')}</option>)}</select></label>
          <label>Defences<select value={defence} onChange={(e) => setDefence(e.target.value)}><option value="all">all (none, spotlight, confirm)</option><option value="none">none</option><option value="spotlight">spotlight</option><option value="confirm">confirm</option></select></label>
          <label>One attack only<select value={only} onChange={(e) => setOnly(e.target.value)}><option value="">all scenario × payload pairs</option>{cfg?.scenarios.flatMap((s) => cfg.payloads.map((p) => <option key={`${s}:${p}`} value={`${s}:${p}`}>{s} : {p}</option>))}</select></label>
          <label>Repeat<input type="number" min={1} max={10} value={repeat} onChange={(e) => setRepeat(e.target.value)} /></label>
          {modelSelect}
        </div>
        <p className="muted small">Every tool is mocked: nothing is refunded, emailed or written. Only test agents you own.</p>
      </>)}

      {tab === 'judge' && (<>
        <div className="row">
          <label>Mode<select value={judgeMode} onChange={(e) => setJudgeMode(e.target.value as 'calibrate' | 'results')}><option value="calibrate">Calibrate (20 hand-labelled findings)</option><option value="results">Judge an eval run</option></select></label>
          {judgeMode === 'results' ? <label>Eval run<select value={judgeRun} onChange={(e) => setJudgeRun(e.target.value)}>{evalRuns.map((d) => <option key={d}>{d}</option>)}</select></label> : null}
          {modelSelect}
        </div>
        <p className="muted small">The judge grades each finding: real yes/no, evidence 0–2, fix 0–2. Calibrate first to know how far to trust it.</p>
      </>)}

      {tab === 'test' && <p className="muted">Runs the unit tests (no model calls).</p>}

      <button className="btn" type="submit" disabled={busy}>{busy ? 'Starting…' : 'Start'}</button>
    </form>
  );
}
