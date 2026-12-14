import 'server-only';

/** Same-origin check for state-changing requests, so another site open in the browser can't start jobs here. */
export function sameOrigin(req: Request): boolean {
  const origin = req.headers.get('origin');
  const host = req.headers.get('host');
  if (!origin || !host) return false;
  try { return new URL(origin).host === host; } catch { return false; }
}
