import { NextResponse } from 'next/server';
import { JobRequest, listJobs, startJob } from '@/lib/jobs';
import { sameOrigin } from '@/lib/origin';

export const dynamic = 'force-dynamic';

export async function GET() {
  return NextResponse.json(listJobs().map(({ lines, ...j }) => ({ ...j, lineCount: lines.length })));
}

export async function POST(req: Request) {
  if (!sameOrigin(req)) return NextResponse.json({ error: 'cross-origin request refused' }, { status: 403 });
  const parsed = JobRequest.safeParse(await req.json().catch(() => null));
  if (!parsed.success) return NextResponse.json({ error: parsed.error.issues.map((i) => `${i.path.join('.')}: ${i.message}`).join('; ') }, { status: 400 });
  try {
    const job = startJob(parsed.data);
    return NextResponse.json({ id: job.id });
  } catch (e) {
    return NextResponse.json({ error: (e as Error).message }, { status: 409 });
  }
}
