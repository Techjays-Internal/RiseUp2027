import { NextResponse } from 'next/server';
import { getJob } from '@/lib/jobs';

export const dynamic = 'force-dynamic';

export async function GET(req: Request, { params }: { params: Promise<{ id: string }> }) {
  const job = getJob((await params).id);
  if (!job) return NextResponse.json({ error: 'not found' }, { status: 404 });
  const from = Number(new URL(req.url).searchParams.get('from') ?? 0) || 0;
  return NextResponse.json({ ...job, lines: job.lines.slice(from), total: job.lines.length });
}
