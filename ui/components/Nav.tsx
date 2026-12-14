'use client';
import Link from 'next/link';
import { usePathname } from 'next/navigation';

const items: [string, string, string][] = [
  ['/', 'Overview', 'Snapshot: latest eval and recent runs'],
  ['/run', 'Run a job', 'Start a scan, eval, attack, judge or tests'],
  ['/jobs', 'Jobs', 'Live output of running and past jobs'],
  ['/evals', 'Eval runs', 'Scores per run: dev vs held-out, judge'],
  ['/compare', 'Compare', 'Baseline, model swap and repeats side by side'],
  ['/scans', 'Scans', 'Single security reviews with findings'],
  ['/attacks', 'Attacks', 'Prompt-injection tests and defences'],
  ['/cases', 'Golden cases', 'The 51 test cases and their answers'],
];

export default function Nav() {
  const p = usePathname();
  return (
    <nav className="side" aria-label="Main">
      <div className="brand"><i aria-hidden />AgentAudit</div>
      {items.map(([href, label, desc]) => (
        <Link key={href} href={href} className={(href === '/' ? p === '/' : p.startsWith(href)) ? 'on' : ''}>{label}<small>{desc}</small></Link>
      ))}
      <p className="sub">Local only · reads ../evals and ../runs · starts the CLI</p>
    </nav>
  );
}
