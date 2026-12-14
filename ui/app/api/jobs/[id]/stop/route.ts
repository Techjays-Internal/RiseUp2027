import { NextResponse } from 'next/server';
import { stopJob } from '@/lib/jobs';
import { sameOrigin } from '@/lib/origin';

export async function POST(req: Request, { params }: { params: Promise<{ id: string }> }) {
  if (!sameOrigin(req)) return NextResponse.json({ error: 'cross-origin request refused' }, { status: 403 });
  return NextResponse.json({ stopped: stopJob((await params).id) });
}
