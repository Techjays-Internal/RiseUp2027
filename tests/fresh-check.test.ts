import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync, writeFileSync, existsSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { expect, test } from "vitest";
import { cloneCommitted, readmeSetup, runFreshCheck } from "../scripts/fresh-check.ts";

test("reads the shell block under ## Setup and nothing else", () => {
  const md = [
    "# X", "```sh", "rm -rf /", "```",
    "## Setup", "Some words.", "", "```sh", "npm ci && npm --prefix demo-app ci", "# a comment", "npx playwright install chromium", "```",
    "## Run", "```sh", "npm run hunt", "```",
  ].join("\n");
  expect(readmeSetup(md)).toEqual(["npm ci && npm --prefix demo-app ci", "npx playwright install chromium"]);
  expect(() => readmeSetup("# no setup here")).toThrow(/Setup/);
});

test("the real README has setup commands that install both packages exactly", () => {
  const cmds = readmeSetup(readFileSync("README.md", "utf8")).join("\n");
  expect(cmds).toMatch(/npm ci/);
  expect(cmds).toMatch(/npm --prefix demo-app ci/);
});

function tinyRepo(): string {
  const dir = mkdtempSync(join(tmpdir(), "fresh-src-"));
  const git = (...a: string[]) => execFileSync("git", a, { cwd: dir, stdio: "ignore" });
  git("init", "-q");
  writeFileSync(join(dir, "committed.txt"), "v1");
  git("add", ".");
  git("-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "one");
  git("tag", "v1");
  writeFileSync(join(dir, "committed.txt"), "v2");
  git("add", ".");
  git("-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "two");
  writeFileSync(join(dir, "uncommitted.txt"), "x");
  writeFileSync(join(dir, "committed.txt"), "dirty");
  return dir;
}

test("clones the committed repo, not the working folder, at the asked ref", () => {
  const src = tinyRepo();
  const head = cloneCommitted(src, "HEAD");
  const tag = cloneCommitted(src, "v1");
  try {
    expect(readFileSync(join(head, "committed.txt"), "utf8")).toBe("v2");
    expect(existsSync(join(head, "uncommitted.txt"))).toBe(false);
    expect(readFileSync(join(tag, "committed.txt"), "utf8")).toBe("v1");
  } finally {
    for (const d of [src, head, tag]) rmSync(d, { recursive: true, force: true });
  }
}, 30_000); // 8 git commands and 2 clones: the 5 s default timed out while other test files ran in parallel

test("fails when a step fails and stops there", () => {
  const ran: string[] = [];
  const run = (cmd: string) => { ran.push(cmd); return cmd === "npm run check" ? 2 : 0; };
  const r = runFreshCheck("/tmp/x", ["npm ci"], run);
  expect(r).toEqual({ ok: false, failed: "npm run check" });
  expect(ran).toEqual(["npm ci", "npm run check"]);
  expect(runFreshCheck("/tmp/x", ["npm ci"], () => 0)).toEqual({ ok: true });
});
