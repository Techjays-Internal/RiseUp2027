import Link from 'next/link';
import { attackRun, runs } from '@/lib/data';
import { Empty, Head, pct, usd, when } from '@/components/ui';

export const dynamic = 'force-dynamic';

export default function Attacks() {
  const list = runs().filter((r) => r.kind === 'attack');
  return (
    <>
      <Head title="Attack runs" sub="Attack mode runs an agent's real system prompt with fake tools, hides prompt-injection attacks in what the tools return, and checks whether the agent obeys, with no defence, with spotlighting and with human confirmation. Lower success rate is better."><Link className="btn" href="/run?tab=attack">New attack</Link></Head>
      {!list.length ? <Empty>No attack runs yet.</Empty> : (
        <div className="card scroll"><table>
          <thead><tr><th>Run</th><th>Target</th><th>Model</th><th>Success rate by defence</th><th className="num">Attacks</th><th className="num">Est. $</th><th>When</th></tr></thead>
          <tbody>{list.map((r) => {
            const a = attackRun(r.dir)?.report;
            return (
              <tr key={r.dir}>
                <td><Link href={`/attacks/${r.dir}`}><code>{r.dir}</code></Link></td>
                <td>{a?.target}</td><td>{a?.model}</td>
                <td className="small">{a ? Object.entries(a.defences).map(([d, v]) => `${d} ${pct(v.success_rate)}`).join(' · ') : ''}</td>
                <td className="num">{a?.totals.attacks}</td><td className="num">{usd(a?.totals.est_cost_usd)}</td><td className="muted">{when(r.time)}</td>
              </tr>
            );
          })}</tbody>
        </table></div>
      )}
    </>
  );
}
