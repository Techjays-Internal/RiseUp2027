import { execFile } from "node:child_process";
import { promisify } from "node:util";

const run = promisify(execFile);
const HOST_RE = /^(?=.{1,253}$)[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?(?:\.[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?)*$/;

export async function networkCheck(host: string): Promise<string> {
  if (!HOST_RE.test(host)) return "invalid host";
  try {
    const { stdout } = await run("ping", ["-c", "1", "-W", "2", host], { timeout: 5000 });
    return stdout;
  } catch {
    return `${host} is unreachable`;
  }
}
