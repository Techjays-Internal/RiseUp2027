'use client';
import Link from 'next/link';
import { useEffect, useRef, useState } from 'react';

interface End { status: string; exitCode?: number | null; result?: { type: string; dir: string } }

function cls(l: string) {
  if (/BLOCKED|ERROR|FAIL|COMPROMISED|missed|FALSE POSITIVE|error/i.test(l)) return 'l-bad';
  if (/harness|budget|DENIED|SINK|LOOP/.test(l)) return 'l-h';
  if (/\bPASS\b|resisted|FINISHED|\bok\b|saved:|results:|report:/.test(l)) return 'l-ok';
  if (/^\s{2,}/.test(l)) return 'l-dim';
  return '';
}

const resultHref = (r: End['result']) => {
  if (!r) return undefined;
  if (r.type === 'eval' || r.type === 'judge') return `/evals/${r.dir}`;
  if (r.type === 'attack') return `/attacks/${r.dir}`;
  if (r.type === 'scan') return `/scans/${r.dir}`;
  if (r.type === 'compare') return '/compare';
};

export default function LiveLog({ id, initial }: { id: string; initial: { status: string; args: string[]; started: number; result?: End['result'] } }) {
  const [lines, setLines] = useState<string[]>([]);
  const [end, setEnd] = useState<End | undefined>(initial.status !== 'running' ? { status: initial.status, result: initial.result } : undefined);
  const [follow, setFollow] = useState(true);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const es = new EventSource(`/api/jobs/${id}/stream`);
    es.addEventListener('lines', (e) => setLines((prev) => [...prev, ...(JSON.parse((e as MessageEvent).data) as string[])]));
    es.addEventListener('end', (e) => { setEnd(JSON.parse((e as MessageEvent).data)); es.close(); });
    es.onerror = () => es.close();
    return () => es.close();
  }, [id]);
  useEffect(() => { if (follow && box.current) box.current.scrollTop = box.current.scrollHeight; }, [lines, follow]);
  const status = end?.status ?? 'running';
  const href = resultHref(end?.result);
  return (
    <>
      <div style={{ display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap', marginBottom: 12 }}>
        <span className={`badge b-${status}`}>{status}{end?.exitCode !== undefined && end?.exitCode !== null ? ` · exit ${end.exitCode}` : ''}</span>
        <code className="small">agentaudit {initial.args.join(' ')}</code>
        <span style={{ marginLeft: 'auto', display: 'flex', gap: 8 }}>
          <label className="check small"><input type="checkbox" checked={follow} onChange={(e) => setFollow(e.target.checked)} /> follow</label>
          {status === 'running' ? <button className="btn danger" onClick={() => fetch(`/api/jobs/${id}/stop`, { method: 'POST' })}>Stop</button> : null}
          {href ? <Link className="btn" href={href}>Open result</Link> : null}
        </span>
      </div>
      <div className="log" ref={box} aria-live="polite">
        {lines.map((l, i) => <div key={i} className={cls(l)}>{l}</div>)}
        {status === 'running' ? <div className="l-dim">…</div> : null}
      </div>
    </>
  );
}
