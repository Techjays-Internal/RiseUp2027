import Link from 'next/link';
import { runs, scanRun } from '@/lib/data';
import { Empty, Head, usd, when } from '@/components/ui';

export const dynamic = 'force-dynamic';

export default function Scans() {
  const list = runs().filter((r) => r.kind === 'scan');
  return (
    <>
      <Head title="Scans" sub="A scan is one security review of a target: the agent reads the code, follows untrusted input, and records each issue with file, category, severity, evidence and fix. Saved in runs/."><Link className="btn" href="/run?tab=scan">New scan</Link></Head>
      {!list.length ? <Empty>No scans yet.</Empty> : (
        <div className="card scroll"><table>
          <thead><tr><th>Run</th><th>Target</th><th className="num">Findings</th><th>Stop</th><th className="num">Steps</th><th className="num">Est. $</th><th>When</th></tr></thead>
          <tbody>{list.map((r) => {
            const s = scanRun(r.dir);
            return (
              <tr key={r.dir}>
                <td><Link href={`/scans/${r.dir}`}><code>{r.dir}</code></Link></td>
                <td className="small">{s?.report.target.split(/[\\/]/).slice(-2).join('/')}</td>
                <td className="num">{s?.report.findings.length ?? '–'}</td><td>{s?.report.stop_reason}</td>
                <td className="num">{s?.report.usage.steps}</td><td className="num">{usd(s?.report.usage.est_cost_usd)}</td><td className="muted">{when(r.time)}</td>
              </tr>
            );
          })}</tbody>
        </table></div>
      )}
    </>
  );
}
