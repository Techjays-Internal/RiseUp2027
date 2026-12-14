import Link from 'next/link';
import { listJobs } from '@/lib/jobs';
import { Badge, Empty, Head, when } from '@/components/ui';

export const dynamic = 'force-dynamic';

export default function Jobs() {
  const jobs = listJobs();
  return (
    <>
      <Head title="Jobs" sub="Every job started from this UI since the server started. Click one to watch its live output or open its result. The list clears when the server restarts; logs stay in runs/ui-jobs/."><Link className="btn" href="/run">Run a job</Link></Head>
      {!jobs.length ? <Empty>No jobs yet.</Empty> : (
        <div className="card scroll"><table>
          <thead><tr><th>Job</th><th>Status</th><th>Command</th><th>Started</th><th className="num">Duration</th></tr></thead>
          <tbody>{jobs.map((j) => (
            <tr key={j.id}>
              <td><Link href={`/jobs/${j.id}`}><code>{j.id}</code></Link></td>
              <td><Badge v={j.status} /></td>
              <td className="small"><code>{j.args.join(' ').replace(/[A-Z]:\\\S+\\|\/\S+\//g, '…/')}</code></td>
              <td className="muted">{when(j.started)}</td>
              <td className="num">{Math.round(((j.ended ?? Date.now()) - j.started) / 1000)} s</td>
            </tr>
          ))}</tbody>
        </table></div>
      )}
    </>
  );
}
