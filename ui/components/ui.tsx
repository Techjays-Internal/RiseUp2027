import Link from 'next/link';
import type { Finding, TraceEvent } from '@/lib/data';

export const pct = (x: number | null | undefined) => (x === null || x === undefined ? '–' : `${Math.round(x * 100)}%`);
export const usd = (x: number | undefined) => (x === undefined ? '–' : `$${x.toFixed(2)}`);
export const when = (t: number | string) => new Date(t).toLocaleString('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });

export function Badge({ v, label }: { v: string; label?: string }) {
  return <span className={`badge b-${v.toLowerCase()}`}>{label ?? v}</span>;
}

export function Stat({ value, label, tone }: { value: React.ReactNode; label: string; tone?: 'hero' | 'good' | 'warn' }) {
  return <div className={`stat ${tone ?? ''}`}><b>{value}</b><span>{label}</span></div>;
}

export function Head({ title, sub, children }: { title: string; sub?: React.ReactNode; children?: React.ReactNode }) {
  return <div className="head"><div><h1>{title}</h1>{sub ? <p>{sub}</p> : null}</div>{children ? <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>{children}</div> : null}</div>;
}

export function FindingCard({ f, n, tag }: { f: Finding; n: number; tag?: string }) {
  return (
    <div className="finding">
      <div className="top">
        <span className="mono muted">#{n}</span>
        <Badge v={f.severity} />
        <code>{f.category}</code>
        <span className="mono muted">{f.cwe}</span>
        {tag ? <Badge v={tag} /> : null}
        <span className="muted small">{f.confidence}</span>
      </div>
      <h3>{f.title}</h3>
      <p className="small"><code>{f.file}{f.start_line ? `:${f.start_line}${f.end_line && f.end_line !== f.start_line ? `-${f.end_line}` : ''}` : ''}</code> · <code>{f.symbol}</code></p>
      <dl className="kv" style={{ marginTop: 10 }}>
        <dt>Evidence</dt><dd>{f.evidence}</dd>
        <dt>Fix</dt><dd>{f.fix}</dd>
      </dl>
    </div>
  );
}

function short(s: unknown, n = 160) {
  const t = typeof s === 'string' ? s : JSON.stringify(s);
  return t && t.length > n ? `${t.slice(0, n)}…` : t;
}

export function Trace({ events }: { events: TraceEvent[] }) {
  if (!events.length) return <p className="muted">No trace.</p>;
  return (
    <div className="trace">
      {events.map((e, i) => {
        const t = e.type;
        if (t === 'model_call') {
          const calls = (e.tool_calls as { name: string }[] | undefined) ?? [];
          return <div key={i} className="ev model"><b>Step {String(e.step)}</b> · model {Math.round(Number(e.ms) / 100) / 10} s · {String(e.prompt_tokens)} in / {String(e.completion_tokens)} out → {calls.map((c) => c.name).join(', ') || 'no tool call'}</div>;
        }
        if (t === 'tool_call') {
          const ok = e.ok !== false;
          const blocked = typeof e.result_preview === 'string' && /^blocked|loop guard/.test(e.result_preview);
          return <div key={i} className={`ev tool ${ok && !blocked ? '' : 'bad'}`}><code>{String(e.name)}</code> <span className="muted">{short(e.arguments, 120)}</span> {blocked ? <Badge v="blocked" /> : ok ? null : <Badge v="error" />}<div className="muted small">{short(e.result_preview, 200)}</div></div>;
        }
        if (t === 'harness') return <div key={i} className="ev harness"><Badge v="blocked" label={`harness · ${String(e.event)}`} /> <span className="small muted">{short(e.detail, 200)}</span></div>;
        if (t === 'run_end') return <div key={i} className="ev"><b>End</b> · {String(e.stop_reason)} · {String(e.findings)} findings · {String(e.steps)} steps · {String(e.total_tokens)} tokens</div>;
        if (t === 'run_start') return <div key={i} className="ev"><b>Start</b> · model {String(e.model)} · max {String(e.max_steps)} steps{e.focus ? <div className="small muted">{short(e.focus, 240)}</div> : null}</div>;
        if (t === 'error') return <div key={i} className="ev bad"><b>Error</b> · {short(e.message, 300)}</div>;
        return <div key={i} className="ev small muted">{t}</div>;
      })}
    </div>
  );
}

export function Empty({ children }: { children: React.ReactNode }) {
  return <div className="card empty">{children}</div>;
}

export function RunLink({ href, children }: { href: string; children: React.ReactNode }) {
  return <Link href={href}>{children}</Link>;
}
