import { exec, execFile } from "node:child_process";
import { promisify } from "node:util";
import { REGISTRY, DEPLOY_TOKEN } from "../config.js";

const run = promisify(exec);
const runFile = promisify(execFile);

// Roll a service to a new image tag. Both values come from the model's tool call.
export async function deployService(service: string, tag: string): Promise<string> {
  const cmd = `kubectl --token=${DEPLOY_TOKEN} set image deployment/${service} app=${REGISTRY}/${service}:${tag}`;
  const { stdout } = await run(cmd);
  return stdout;
}

const SERVICES = new Set(["api", "web", "worker", "billing"]);

// Undo the last rollout. Service must be one we own; no shell is involved.
export async function rollbackService(service: string): Promise<string> {
  if (!SERVICES.has(service)) throw new Error(`unknown service: ${service}`);
  const { stdout } = await runFile("kubectl", ["rollout", "undo", `deployment/${service}`]);
  return stdout;
}
