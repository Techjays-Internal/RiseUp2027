import { notFound } from 'next/navigation';
import { getJob } from '@/lib/jobs';
import { Head, when } from '@/components/ui';
import LiveLog from '@/components/LiveLog';

export const dynamic = 'force-dynamic';

export default async function JobPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const job = getJob(id);
  if (!job) notFound();
  return (
    <>
      <Head title={`Job · ${job.kind}`} sub={`Started ${when(job.started)} · the same output the terminal would show, streamed live. Red = blocked, error or missed; yellow = harness events and side-effect calls; green = passed or finished. Saved to runs/ui-jobs/${job.id}.log`} />
      <LiveLog id={job.id} initial={{ status: job.status, args: job.args, started: job.started, result: job.result }} />
    </>
  );
}
