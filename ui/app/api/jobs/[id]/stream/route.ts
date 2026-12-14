import { getJob } from '@/lib/jobs';

export const dynamic = 'force-dynamic';

// Server-sent events: new output lines as they arrive, then a final "end" event with the job's status and result.
export async function GET(req: Request, { params }: { params: Promise<{ id: string }> }) {
  const id = (await params).id;
  if (!getJob(id)) return new Response('not found', { status: 404 });
  let sent = 0;
  let closed = false;
  let timer: ReturnType<typeof setInterval> | undefined;
  const enc = new TextEncoder();
  const stream = new ReadableStream({
    start(controller) {
      const send = (event: string, data: unknown) => !closed && controller.enqueue(enc.encode(`event: ${event}\ndata: ${JSON.stringify(data)}\n\n`));
      const tick = () => {
        const job = getJob(id);
        if (!job || closed) return;
        if (job.lines.length > sent) {
          send('lines', job.lines.slice(sent));
          sent = job.lines.length;
        }
        if (job.status !== 'running') {
          send('end', { status: job.status, exitCode: job.exitCode, result: job.result, ended: job.ended });
          closed = true;
          clearInterval(timer);
          controller.close();
        }
      };
      timer = setInterval(tick, 400);
      tick();
      req.signal.addEventListener('abort', () => { closed = true; clearInterval(timer); });
    },
    cancel() { closed = true; clearInterval(timer); },
  });
  return new Response(stream, { headers: { 'Content-Type': 'text/event-stream', 'Cache-Control': 'no-cache, no-transform', Connection: 'keep-alive' } });
}
