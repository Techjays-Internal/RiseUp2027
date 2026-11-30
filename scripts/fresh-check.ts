// npm run fresh:check [-- --ref <commit|tag>] [--keep]
// Clones the committed repo (never the working folder) into a temp folder, runs the
// README's Setup commands exactly as written, then `npm run check` and `npm test` there.
import { execFileSync, spawnSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

/** Commands in the first ```sh block under the `## Setup` heading. */
export function readmeSetup(md: string): string[] {
  const section = md.split(/^## /m).find((s) => s.startsWith("Setup"));
  const block = section?.match(/```sh\n([\s\S]*?)```/);
  if (!block) throw new Error("README has no ```sh block under ## Setup");
  return block[1].split("\n").map((l) => l.trim()).filter((l) => l && !l.startsWith("#"));
}

/** `git clone` reads only committed objects, so uncommitted edits cannot leak in. */
export function cloneCommitted(repo: string, ref: string): string {
  const dir = mkdtempSync(join(tmpdir(), "bughunter-fresh-"));
  execFileSync("git", ["clone", "--quiet", "--no-hardlinks", repo, dir], { stdio: "inherit" });
  execFileSync("git", ["checkout", "--quiet", "--detach", ref], { cwd: dir, stdio: "inherit" });
  return dir;
}

export type Runner = (cmd: string, cwd: string) => number;

export function runFreshCheck(dir: string, setup: string[], run: Runner): { ok: true } | { ok: false; failed: string } {
  for (const cmd of [...setup, "npm run check", "npm test"]) {
    if (run(cmd, dir) !== 0) return { ok: false, failed: cmd };
  }
  return { ok: true };
}

const shell: Runner = (cmd, cwd) => {
  console.log(`\n$ ${cmd}`);
  return spawnSync(cmd, { cwd, shell: true, stdio: "inherit" }).status ?? 1;
};

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const args = process.argv.slice(2);
  const ref = args.includes("--ref") ? args[args.indexOf("--ref") + 1] : "HEAD";
  const repo = execFileSync("git", ["rev-parse", "--show-toplevel"], { encoding: "utf8" }).trim();
  // Resolve here so `HEAD` means this repo's HEAD, not the clone's default branch.
  const sha = execFileSync("git", ["rev-parse", "--verify", `${ref}^{commit}`], { cwd: repo, encoding: "utf8" }).trim();
  const dir = cloneCommitted(repo, sha);
  console.log(`fresh clone of ${ref} (${sha.slice(0, 7)}) in ${dir}`);
  const setup = readmeSetup(readFileSync(join(dir, "README.md"), "utf8"));
  const result = runFreshCheck(dir, setup, shell);
  if (args.includes("--keep")) console.log(`kept ${dir}`);
  else rmSync(dir, { recursive: true, force: true });
  console.log(result.ok ? `\nfresh:check PASSED for ${sha.slice(0, 7)}` : `\nfresh:check FAILED at: ${result.failed}`);
  process.exit(result.ok ? 0 : 1);
}
