'use client';
import { useRouter } from 'next/navigation';
import { useState } from 'react';

export async function startJob(req: unknown): Promise<string> {
  const res = await fetch('/api/jobs', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(req) });
  const body = await res.json();
  if (!res.ok) throw new Error(body.error ?? `HTTP ${res.status}`);
  return body.id as string;
}

export default function JobButton({ label, req, ghost, small }: { label: string; req: unknown; ghost?: boolean; small?: boolean }) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  return (
    <span style={{ display: 'inline-flex', flexDirection: 'column', gap: 4 }}>
      <button type="button" className={`btn ${ghost ? 'ghost' : ''}`} style={small ? { minHeight: 32, padding: '4px 12px', fontSize: 13 } : undefined} disabled={busy}
        onClick={async () => {
          setBusy(true); setErr('');
          try { router.push(`/jobs/${await startJob(req)}`); } catch (e) { setErr((e as Error).message); setBusy(false); }
        }}>{busy ? 'Starting…' : label}</button>
      {err ? <span className="small" style={{ color: 'var(--red)', maxWidth: 320 }}>{err}</span> : null}
    </span>
  );
}
