import { Suspense } from 'react';
import { attackConfigIds, attackConfigs, evalRuns, goldenCases } from '@/lib/data';
import { Head } from '@/components/ui';
import RunForm from '@/components/RunForm';

export const dynamic = 'force-dynamic';

export default function Run() {
  const cases = goldenCases().map((c) => ({ id: c.id, title: c.title, set: c.set ?? 'dev' }));
  const configs = attackConfigs().map((p) => ({ path: p, ...attackConfigIds(p) }));
  return (
    <>
      <Head title="Run a job" sub="Starts an AgentAudit command on this machine, exactly as the terminal would. One job at a time; SubAPI must be running. You land on the live output when it starts." />
      <Suspense><RunForm cases={cases} attackConfigs={configs} evalRuns={evalRuns().map((r) => r.dir)} /></Suspense>
    </>
  );
}
