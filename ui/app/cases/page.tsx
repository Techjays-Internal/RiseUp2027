import Link from 'next/link';
import { goldenCases } from '@/lib/data';
import { Badge, Head } from '@/components/ui';
import JobButton from '@/components/JobButton';

export const dynamic = 'force-dynamic';

export default async function Cases({ searchParams }: { searchParams: Promise<{ set?: string }> }) {
  const { set } = await searchParams;
  const all = goldenCases();
  const list = set ? all.filter((c) => (c.set ?? 'dev') === set) : all;
  return (
    <>
      <Head title="Golden cases" sub={`${all.length} test cases with known answers. Each names the code to review, the issues that must be found, and safe code that must not be flagged. Dev cases were used while tuning; held-out cases were written afterwards. Scan runs one case right away.`}>
        <Link className="btn ghost" href="/cases">All</Link><Link className="btn ghost" href="/cases?set=dev">Dev</Link><Link className="btn ghost" href="/cases?set=heldout">Held-out</Link>
      </Head>
      <div className="card scroll"><table>
        <thead><tr><th>Case</th><th>Set</th><th>Target</th><th>Expected issues</th><th>Safe-code traps</th><th></th></tr></thead>
        <tbody>{list.map((c) => (
          <tr key={c.id}>
            <td><b>{c.id}</b> <div className="small">{c.title}</div></td>
            <td><Badge v={c.set ?? 'dev'} /></td>
            <td className="small">{c.target?.name ?? 'mcpgoat'}</td>
            <td className="small">{c.expected.map((e) => `${e.symbol}: ${e.categories.join('/')}`).join(' · ') || <span className="muted">none</span>}</td>
            <td className="small">{(c.must_not ?? []).map((t) => t.symbols[0]).join(', ')}</td>
            <td><JobButton label="Scan" small ghost req={{ kind: 'scan', case: c.id, engine: 'aisdk' }} /></td>
          </tr>
        ))}</tbody>
      </table></div>
    </>
  );
}
